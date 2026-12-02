"""Tests for the public review API used by the web frontend."""

import time

import pytest
from fastapi.testclient import TestClient

from prguard_ai.api import public
from prguard_ai.config.settings import settings
from prguard_ai.main import app

SAMPLE_DIFF = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,2 +1,3 @@
 import os
+query = "SELECT * FROM users WHERE id = " + user_id
"""


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    # Per-client token quotas persist in (fake) Redis across tests; the dedicated
    # quota test re-enables them.
    monkeypatch.setattr(settings, "public_daily_tokens_per_ip", 0)
    # The shipped default is one live review per hour; tests that aren't about the
    # rate limit need room for several submissions.
    monkeypatch.setattr(settings, "public_reviews_per_hour", 10)
    public.reset_rate_limits()
    public._jobs.clear()
    yield
    public.reset_rate_limits()


@pytest.fixture
def client():
    return TestClient(app)


def _wait(client, job_id, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = client.get(f"/api/reviews/{job_id}").json()
        if body["status"] in ("done", "failed"):
            return body
        time.sleep(0.05)
    raise AssertionError("job did not finish")


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("https://github.com/psf/requests/pull/6710", ("psf", "requests", 6710)),
        ("github.com/a/b/pull/1/files", ("a", "b", 1)),
        ("owner/repo#42", ("owner", "repo", 42)),
    ],
)
def test_parse_pr_reference(raw, expected):
    assert public.parse_pr_reference(raw) == expected


@pytest.mark.parametrize("raw", ["https://gitlab.com/a/b/merge_requests/1", "not a url", "a/b#0"])
def test_parse_pr_reference_rejects(raw):
    with pytest.raises(public.PublicError):
        public.parse_pr_reference(raw)


def test_status(client):
    body = client.get("/api/status").json()
    assert body["ok"] is True
    assert body["model"] == settings.llm_model


def test_requires_exactly_one_source(client):
    assert client.post("/api/reviews", json={}).status_code == 422
    assert client.post("/api/reviews", json={"pr_url": "a/b#1", "diff": SAMPLE_DIFF}).status_code == 422


def test_rejects_non_diff(client):
    resp = client.post("/api/reviews", json={"diff": "hello world"})
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "invalid_diff"


def test_rejects_oversized_diff(client, monkeypatch):
    monkeypatch.setattr(settings, "public_max_diff_bytes", 50)
    resp = client.post("/api/reviews", json={"diff": SAMPLE_DIFF})
    assert resp.status_code == 413


def test_pasted_diff_runs_full_pipeline(client):
    resp = client.post("/api/reviews", json={"diff": SAMPLE_DIFF})
    assert resp.status_code == 202
    body = _wait(client, resp.json()["id"])
    assert body["status"] == "done", body
    result = body["result"]
    assert {a["agent"] for a in result["agents"]} == {"security", "logic", "style"}
    assert result["tier"] in {"high", "medium", "low"}
    assert body["stages"]["fetch"]["status"] == "skipped"
    assert body["stages"]["arbitrator"]["status"] == "done"
    for issue in result["issues"]:
        assert "&lt;" not in issue["message"]
        assert issue["agent"]


def test_pr_url_flow_with_mocked_github(client, monkeypatch):
    meta = {"title": "Fix", "url": "https://github.com/a/b/pull/7", "author": "x"}
    monkeypatch.setattr(public, "fetch_pull_request", lambda o, r, n: (meta, SAMPLE_DIFF))
    resp = client.post("/api/reviews", json={"pr_url": "https://github.com/a/b/pull/7"})
    body = _wait(client, resp.json()["id"])
    assert body["status"] == "done"
    assert body["pr"]["title"] == "Fix"
    assert body["result"]["pr_id"].startswith("a/b#7:")


def test_github_not_found_surfaces_friendly_error(client, monkeypatch):
    def boom(o, r, n):
        raise public.PublicError("pr_not_found", "We couldn't find it.", 404)

    monkeypatch.setattr(public, "fetch_pull_request", boom)
    resp = client.post("/api/reviews", json={"pr_url": "a/b#9"})
    body = _wait(client, resp.json()["id"])
    assert body["status"] == "failed"
    assert body["error"]["code"] == "pr_not_found"
    assert body["stages"]["fetch"]["status"] == "failed"


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "public_reviews_per_hour", 2)
    monkeypatch.setattr(public, "_get_executor", lambda: type("E", (), {"submit": lambda *a, **k: None})())
    for _ in range(2):
        assert client.post("/api/reviews", json={"diff": SAMPLE_DIFF}).status_code == 202
    resp = client.post("/api/reviews", json={"diff": SAMPLE_DIFF})
    assert resp.status_code == 429
    assert resp.json()["detail"]["code"] == "rate_limited"


def test_unknown_job(client):
    assert client.get("/api/reviews/" + "0" * 32).status_code == 404
    assert client.get("/api/reviews/../../etc").status_code == 404


def test_cors_allows_vercel_preview(client):
    resp = client.options(
        "/api/reviews",
        headers={"Origin": "https://prguard-abc123.vercel.app", "Access-Control-Request-Method": "POST"},
    )
    assert resp.headers.get("access-control-allow-origin") == "https://prguard-abc123.vercel.app"


def test_webhook_refuses_when_secret_missing(client, monkeypatch):
    monkeypatch.setattr(settings, "github_webhook_secret", "")
    resp = client.post(
        "/webhook",
        content=b"{}",
        headers={"X-GitHub-Event": "pull_request", "X-GitHub-Delivery": "abcdef12-3456"},
    )
    assert resp.status_code == 503


def test_client_ip_uses_rightmost_forwarded_entry_from_trusted_proxy(monkeypatch):
    from starlette.requests import Request as StarletteRequest

    monkeypatch.setattr(settings, "trust_proxy_headers", True)
    monkeypatch.setattr(settings, "trusted_proxies", "10.0.0.0/8")
    scope = {"type": "http", "headers": [(b"x-forwarded-for", b"1.2.3.4, 9.9.9.9")], "client": ("10.0.0.1", 1)}
    assert public.client_ip(StarletteRequest(scope)) == "9.9.9.9"


def test_client_ip_ignores_forwarded_header_from_untrusted_peer(monkeypatch):
    from starlette.requests import Request as StarletteRequest

    monkeypatch.setattr(settings, "trust_proxy_headers", True)
    monkeypatch.setattr(settings, "trusted_proxies", "10.0.0.0/8")
    scope = {"type": "http", "headers": [(b"x-forwarded-for", b"203.0.113.7")], "client": ("192.0.2.1", 1)}
    assert public.client_ip(StarletteRequest(scope)) == "192.0.2.1"


def test_rotating_forwarded_header_does_not_reset_rate_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "public_reviews_per_hour", 2)
    monkeypatch.setattr(public, "_get_executor", lambda: type("E", (), {"submit": lambda *a, **k: None})())
    codes = [
        client.post("/api/reviews", json={"diff": SAMPLE_DIFF}, headers={"X-Forwarded-For": f"203.0.113.{i}"}).status_code
        for i in range(4)
    ]
    assert codes == [202, 202, 429, 429]


def test_oversized_diff_counts_against_rate_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "public_reviews_per_hour", 2)
    monkeypatch.setattr(settings, "public_max_diff_bytes", 1000)
    big = SAMPLE_DIFF + ("+x = 1\n" * 400)
    codes = [client.post("/api/reviews", json={"diff": big}).status_code for _ in range(3)]
    assert codes == [413, 413, 429]


def test_body_size_limit_rejects_before_parsing(client):
    resp = client.post(
        "/api/reviews",
        content=b"{" + b" " * (settings.public_max_diff_bytes * 3) + b"}",
        headers={"content-type": "application/json"},
    )
    assert resp.status_code == 413
    assert resp.json()["detail"]["code"] == "body_too_large"


def test_per_client_token_quota(client, monkeypatch):
    from prguard_ai.task_queue.redis_client import get_redis

    monkeypatch.setattr(settings, "public_daily_tokens_per_ip", 1200)
    monkeypatch.setattr(public, "_get_executor", lambda: type("E", (), {"submit": lambda *a, **k: None})())
    for key in get_redis().scan_iter("prguard:budget:__client__:*"):
        get_redis().delete(key)
    diff = SAMPLE_DIFF + ("+y = 2\n" * 60)  # ~540 bytes -> ~540-token estimate; two fit under 1200
    assert client.post("/api/reviews", json={"diff": diff}).status_code == 202
    assert client.post("/api/reviews", json={"diff": diff}).status_code == 202
    resp = client.post("/api/reviews", json={"diff": diff})
    assert resp.status_code == 429
    assert resp.json()["detail"]["code"] == "quota_exceeded"


def _fake_github(private: bool, calls: list):
    class Resp:
        def __init__(self, status, payload=None, body=b""):
            self.status_code, self._payload, self._body, self.text = status, payload, body, ""

        def json(self):
            return self._payload

        def iter_content(self, chunk_size=1):
            yield self._body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def get(url, headers=None, timeout=None, stream=False):
        calls.append({"url": url, "auth": (headers or {}).get("Authorization"), "stream": stream})
        if stream:
            return Resp(200, body=SAMPLE_DIFF.encode())
        return Resp(200, {"title": "t", "base": {"ref": "main", "repo": {"private": private, "visibility": "private" if private else "public"}}})

    return get


def test_fetch_never_sends_server_github_token(monkeypatch):
    calls: list = []
    monkeypatch.setattr(settings, "github_token", "server-repo-token")
    monkeypatch.setattr(settings, "public_github_token", "")
    monkeypatch.setattr(public.requests, "get", _fake_github(False, calls))
    meta, diff = public.fetch_pull_request("o", "r", 1)
    assert diff == SAMPLE_DIFF
    assert all(c["auth"] is None for c in calls)


def test_fetch_refuses_private_repository(monkeypatch):
    calls: list = []
    monkeypatch.setattr(public.requests, "get", _fake_github(True, calls))
    with pytest.raises(public.PublicError) as exc:
        public.fetch_pull_request("o", "r", 1)
    assert exc.value.code == "pr_not_found"
    assert not any(c["stream"] for c in calls), "diff must not be fetched for a private repo"


def test_default_is_one_live_review_per_hour():
    from prguard_ai.config.settings import Settings

    assert Settings(_env_file=None, PRGUARD_OFFLINE_MODE=True).public_reviews_per_hour == 1
