"""Public HTTP API consumed by the PRGuard web frontend.

Flow: ``POST /api/reviews`` validates input, fetches the diff, and queues a job;
the client polls ``GET /api/reviews/{id}`` for stage-by-stage progress and the
final report. Jobs live in process memory, which suits a single-replica
deployment such as a Hugging Face Space.
"""

from __future__ import annotations

import hashlib
import ipaddress
import logging
import re
import threading
import time
import uuid
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Deque, Dict, Literal, Optional

import requests
from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, model_validator

from prguard_ai.config.settings import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["public"])

_PR_URL = re.compile(
    r"^\s*(?:https?://)?(?:www\.)?github\.com/"
    r"(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+)/pull/(?P<number>\d+)(?:[/?#].*)?\s*$"
)
_SHORT_REF = re.compile(r"^\s*(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+)#(?P<number>\d+)\s*$")

_JOB_TTL_SECONDS = 60 * 60
_MAX_PENDING_JOBS = 20
STAGES = ("fetch", "security", "logic", "style", "coordinator", "arbitrator")


class ReviewRequest(BaseModel):
    pr_url: Optional[str] = Field(default=None, max_length=300)
    # Generous character bound; the precise byte limit is enforced by _check_diff.
    diff: Optional[str] = Field(default=None, max_length=1_000_000)

    @model_validator(mode="after")
    def _one_source(self) -> "ReviewRequest":
        has_url = bool(self.pr_url and self.pr_url.strip())
        has_diff = bool(self.diff and self.diff.strip())
        if has_url == has_diff:
            raise ValueError("Provide exactly one of pr_url or diff.")
        return self


class PublicError(Exception):
    def __init__(self, code: str, message: str, http_status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


# --------------------------------------------------------------------------- #
# Rate limiting (per client IP, sliding window, in-process)
# --------------------------------------------------------------------------- #

_rate_lock = threading.Lock()
_rate_hits: Dict[str, Deque[float]] = {}


def _trusted_networks() -> list:
    nets = []
    for raw in settings.trusted_proxies.split(","):
        raw = raw.strip()
        if not raw:
            continue
        try:
            nets.append(ipaddress.ip_network(raw, strict=False))
        except ValueError:
            logger.warning("Ignoring invalid TRUSTED_PROXIES entry %r", raw)
    return nets


def _is_trusted_proxy(peer: str) -> bool:
    try:
        addr = ipaddress.ip_address(peer)
    except ValueError:
        return False
    return any(addr in net for net in _trusted_networks())


def client_ip(request: Request) -> str:
    """Address used to key per-client limits.

    X-Forwarded-For is client-controlled unless a proxy we trust appended to it, so
    it is honoured only when the TCP peer itself is a configured trusted proxy.
    """
    peer = request.client.host if request.client else "unknown"
    if settings.trust_proxy_headers and _is_trusted_proxy(peer):
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            # The rightmost entry is the one our trusted proxy appended.
            return forwarded.split(",")[-1].strip() or peer
    return peer


def _check_rate_limit(ip: str) -> tuple[bool, int]:
    """Return (allowed, retry_after_seconds)."""
    window = 3600.0
    limit = max(1, settings.public_reviews_per_hour)
    now = time.time()
    with _rate_lock:
        hits = _rate_hits.setdefault(ip, deque())
        while hits and hits[0] <= now - window:
            hits.popleft()
        if len(hits) >= limit:
            return False, int(hits[0] + window - now) + 1
        hits.append(now)
        if len(_rate_hits) > 10_000:  # bound memory under abuse
            for key in [k for k, v in _rate_hits.items() if not v][:5_000]:
                _rate_hits.pop(key, None)
        return True, 0


def reset_rate_limits() -> None:
    with _rate_lock:
        _rate_hits.clear()


# --------------------------------------------------------------------------- #
# GitHub fetching
# --------------------------------------------------------------------------- #


def parse_pr_reference(raw: str) -> tuple[str, str, int]:
    match = _PR_URL.match(raw) or _SHORT_REF.match(raw)
    if not match:
        raise PublicError(
            "invalid_pr_url",
            "That doesn't look like a GitHub pull request link. "
            "Use the form https://github.com/owner/repo/pull/123.",
        )
    number = int(match.group("number"))
    if number <= 0:
        raise PublicError("invalid_pr_url", "Pull request numbers start at 1.")
    return match.group("owner"), match.group("repo"), number


def _github_headers(accept: str) -> Dict[str, str]:
    headers = {"Accept": accept, "User-Agent": "prguard-ai", "X-GitHub-Api-Version": "2022-11-28"}
    # Never the webhook/repository credential (GITHUB_TOKEN): an anonymous caller
    # would otherwise borrow its access to private repositories.
    if settings.public_github_token:
        headers["Authorization"] = f"Bearer {settings.public_github_token}"
    return headers


def _raise_for_github(resp: requests.Response, ref: str) -> None:
    if resp.status_code == 404:
        raise PublicError(
            "pr_not_found",
            f"We couldn't find {ref}. It may be private, or the link may be wrong. "
            "For private code, paste the diff instead.",
            404,
        )
    if resp.status_code in (403, 429):
        raise PublicError(
            "github_rate_limited",
            "GitHub is rate-limiting us right now. Try again in a few minutes, or paste the diff instead.",
            503,
        )
    if resp.status_code == 406 or (resp.status_code == 422 and "too large" in resp.text.lower()):
        raise PublicError("diff_too_large", "This pull request is too large for GitHub to return as a diff.", 413)
    if resp.status_code >= 400:
        raise PublicError("github_error", f"GitHub returned an error ({resp.status_code}).", 502)


def fetch_pull_request(owner: str, repo: str, number: int) -> tuple[Dict[str, Any], str]:
    ref = f"{owner}/{repo}#{number}"
    base = f"https://api.github.com/repos/{owner}/{repo}/pulls/{number}"
    not_found = PublicError(
        "pr_not_found",
        f"We couldn't find {ref}. It may be private, or the link may be wrong. "
        "For private code, paste the diff instead.",
        404,
    )
    try:
        meta_resp = requests.get(base, headers=_github_headers("application/vnd.github+json"), timeout=15)
        _raise_for_github(meta_resp, ref)
        data = meta_resp.json()
        repo_info = (data.get("base") or {}).get("repo") or {}
        # Only public repositories: refuse anything GitHub marks private/internal,
        # whatever credential happened to let us see it.
        if repo_info.get("private", True) or repo_info.get("visibility", "public") != "public":
            raise not_found
        diff = _download_diff(base)
    except requests.RequestException as exc:
        raise PublicError("github_unreachable", "We couldn't reach GitHub. Please try again.", 502) from exc

    meta = {
        "title": data.get("title"),
        "url": data.get("html_url"),
        "author": (data.get("user") or {}).get("login"),
        "state": "merged" if data.get("merged_at") else data.get("state"),
        "additions": data.get("additions"),
        "deletions": data.get("deletions"),
        "changed_files": data.get("changed_files"),
        "base": (data.get("base") or {}).get("ref"),
        "head": (data.get("head") or {}).get("ref"),
    }
    return meta, diff


def _download_diff(url: str) -> str:
    """Stream the diff and stop as soon as it exceeds the public size limit."""
    limit = settings.public_max_diff_bytes
    with requests.get(
        url, headers=_github_headers("application/vnd.github.v3.diff"), timeout=30, stream=True
    ) as resp:
        _raise_for_github(resp, url)
        chunks: list[bytes] = []
        size = 0
        for chunk in resp.iter_content(chunk_size=65536):
            size += len(chunk)
            if size > limit:
                kb = limit // 1000
                raise PublicError(
                    "diff_too_large",
                    f"This pull request's diff is larger than {kb} KB, the public reviewer's limit.",
                    413,
                )
            chunks.append(chunk)
    return b"".join(chunks).decode("utf-8", errors="replace")


def _check_diff(diff: str) -> str:
    size = len(diff.encode("utf-8"))
    if size > settings.public_max_diff_bytes:
        kb = settings.public_max_diff_bytes // 1000
        raise PublicError(
            "diff_too_large",
            f"This diff is {size // 1000} KB; the public reviewer accepts up to {kb} KB. "
            "Try reviewing a smaller PR or paste only the files you care about.",
            413,
        )
    if "diff --git" not in diff and not re.search(r"^@@ ", diff, re.M):
        raise PublicError(
            "invalid_diff",
            "This doesn't look like a unified diff. Paste the output of `git diff` or a GitHub .diff link.",
        )
    return diff


# --------------------------------------------------------------------------- #
# Job store
# --------------------------------------------------------------------------- #

_jobs_lock = threading.Lock()
_jobs: Dict[str, Dict[str, Any]] = {}
_executor: ThreadPoolExecutor | None = None


def _get_executor() -> ThreadPoolExecutor:
    global _executor
    if _executor is None:
        _executor = ThreadPoolExecutor(
            max_workers=max(1, settings.public_max_concurrent_reviews),
            thread_name_prefix="prguard-review",
        )
    return _executor


def _new_job(source: Literal["url", "diff"], label: str) -> Dict[str, Any]:
    now = time.time()
    job = {
        "id": uuid.uuid4().hex,
        "status": "queued",
        "source": source,
        "label": label,
        "created_at": now,
        "updated_at": now,
        "stages": {name: {"status": "pending"} for name in STAGES},
        "pr": None,
        "result": None,
        "error": None,
    }
    with _jobs_lock:
        expired = [jid for jid, j in _jobs.items() if now - j["created_at"] > _JOB_TTL_SECONDS]
        for jid in expired:
            _jobs.pop(jid, None)
        pending = sum(1 for j in _jobs.values() if j["status"] in ("queued", "running"))
        if pending >= _MAX_PENDING_JOBS:
            raise PublicError("busy", "The reviewer is busy right now. Please try again in a minute.", 503)
        _jobs[job["id"]] = job
    return job


def _update_job(job_id: str, **fields: Any) -> None:
    with _jobs_lock:
        job = _jobs.get(job_id)
        if job:
            job.update(fields)
            job["updated_at"] = time.time()


def _update_stage(job_id: str, event: Dict[str, Any]) -> None:
    stage = event.get("stage")
    with _jobs_lock:
        job = _jobs.get(job_id)
        if job and stage in job["stages"]:
            job["stages"][stage] = {k: v for k, v in event.items() if k != "stage"}
            job["updated_at"] = time.time()


def _public_job(job: Dict[str, Any]) -> Dict[str, Any]:
    return {k: job[k] for k in ("id", "status", "source", "label", "stages", "pr", "result", "error", "created_at")}


def _execute_job(job_id: str, pr_ref: Optional[tuple[str, str, int]], diff: Optional[str]) -> None:
    from prguard_ai.api.pipeline import run_review

    _update_job(job_id, status="running")
    try:
        if pr_ref:
            owner, repo, number = pr_ref
            _update_stage(job_id, {"stage": "fetch", "status": "running"})
            meta, diff = fetch_pull_request(owner, repo, number)
            _check_diff(diff)
            _update_job(job_id, pr=meta)
            _update_stage(job_id, {"stage": "fetch", "status": "done"})
            repo_full = f"{owner}/{repo}"
            # Job-scoped id so per-PR token budgets don't leak between users
            # reviewing the same popular PR; the repo prefix still drives cost buckets.
            pr_id = f"{repo_full}#{number}:{job_id[:8]}"
            metadata = {"repository": repo_full, "pr_number": number, "pr_id": pr_id, "public": True}
        else:
            assert diff is not None
            _update_stage(job_id, {"stage": "fetch", "status": "skipped"})
            digest = hashlib.sha256(diff.encode("utf-8")).hexdigest()[:12]
            pr_id = f"pasted/diff#{digest}:{job_id[:8]}"
            metadata = {"repository": "pasted/diff", "pr_number": 0, "pr_id": pr_id, "public": True}

        result = run_review(diff, metadata, on_event=lambda e: _update_stage(job_id, e))
        _update_job(job_id, status="done", result=result)
    except PublicError as exc:
        if pr_ref:
            _update_stage(job_id, {"stage": "fetch", "status": "failed"})
        _update_job(job_id, status="failed", error={"code": exc.code, "message": exc.message})
    except Exception as exc:
        logger.exception("Public review job %s failed", job_id)
        from prguard_ai.llm.client import TokenBudgetExceededError

        if isinstance(exc, TokenBudgetExceededError):
            err = {"code": "budget_exceeded", "message": "Today's review budget is used up. Please try again tomorrow."}
        else:
            err = {"code": "internal_error", "message": "Something went wrong while reviewing. Please try again."}
        _update_job(job_id, status="failed", error=err)


def _reserve_client_tokens(ip: str, diff_bytes: int) -> bool:
    """Charge an up-front token estimate (about 4 LLM calls over the diff) to the client."""
    from prguard_ai.cost.budget_manager import reserve_client_tokens

    return reserve_client_tokens(ip, max(1, diff_bytes // 4) * 4)


def _error(exc: PublicError) -> HTTPException:
    return HTTPException(status_code=exc.http_status, detail={"code": exc.code, "message": exc.message})


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #


@router.get("/status")
async def api_status() -> Dict[str, Any]:
    return {
        "ok": True,
        "public_api_enabled": settings.public_api_enabled,
        "model": settings.llm_model,
        "provider": settings.llm_provider,
        "llm_configured": bool(settings.active_llm_api_key) and not settings.prguard_offline_mode,
        "github_token_configured": bool(settings.github_token),
        "daily_token_limit": settings.global_daily_token_limit,
        "limits": {
            "reviews_per_hour": settings.public_reviews_per_hour,
            "max_diff_kb": settings.public_max_diff_bytes // 1000,
        },
    }


@router.post("/reviews", status_code=status.HTTP_202_ACCEPTED)
async def create_review(body: ReviewRequest, request: Request) -> Dict[str, Any]:
    if not settings.public_api_enabled:
        raise _error(PublicError("disabled", "Public reviews are turned off on this server.", 503))

    try:
        ip = client_ip(request)
        # Rate-limit first, so rejected (e.g. oversized) submissions still count.
        allowed, retry_after = _check_rate_limit(ip)
        if not allowed:
            minutes = max(1, retry_after // 60)
            per_hour = settings.public_reviews_per_hour
            allowance = "one live review" if per_hour == 1 else f"{per_hour} live reviews"
            raise PublicError(
                "rate_limited",
                f"The demo allows {allowance} per hour per visitor, and you've used it. "
                f"Try again in about {minutes} min, or open one of the pre-run examples.",
                429,
            )
        pr_ref: Optional[tuple[str, str, int]] = None
        diff: Optional[str] = None
        if body.pr_url:
            pr_ref = parse_pr_reference(body.pr_url)
            label = f"{pr_ref[0]}/{pr_ref[1]}#{pr_ref[2]}"
            estimate = settings.public_max_diff_bytes  # size unknown until fetched
        else:
            diff = _check_diff(body.diff or "")
            label = "Pasted diff"
            estimate = len(diff.encode("utf-8"))
        if not _reserve_client_tokens(ip, estimate):
            raise PublicError(
                "quota_exceeded",
                "You've used today's review allowance from this network. Please try again tomorrow.",
                429,
            )
        job = _new_job("url" if pr_ref else "diff", label)
    except PublicError as exc:
        raise _error(exc) from exc

    _get_executor().submit(_execute_job, job["id"], pr_ref, diff)
    return _public_job(job)


@router.get("/reviews/{job_id}")
async def get_review_job(job_id: str) -> Dict[str, Any]:
    if not re.fullmatch(r"[a-f0-9]{32}", job_id):
        raise _error(PublicError("not_found", "Review not found.", 404))
    with _jobs_lock:
        job = _jobs.get(job_id)
        snapshot = _public_job(job) if job else None
    if snapshot is None:
        raise _error(PublicError("not_found", "This review has expired or never existed.", 404))
    return snapshot


__all__ = ["router", "parse_pr_reference", "reset_rate_limits", "fetch_pull_request"]
