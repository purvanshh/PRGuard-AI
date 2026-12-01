"""Regression tests for the issues found in the security audit (run 1)."""

from __future__ import annotations

import time

import pytest

from prguard_ai.config.settings import settings

TWO_FILE_DIFF = """diff --git a/app/auth.py b/app/auth.py
--- a/app/auth.py
+++ b/app/auth.py
@@ -1,1 +1,4 @@
 import os
+API_SECRET_TOKEN = "sk_live_1234567890abcdefXYZ"
+def run(user_input):
+    return eval(user_input)
diff --git a/zz.txt b/zz.txt
--- a/zz.txt
+++ b/zz.txt
@@ -1,1 +1,2 @@
 a
+b
"""

IN_HUNK_HEADER_DIFF = """diff --git a/app/auth.py b/app/auth.py
--- a/app/auth.py
+++ b/app/auth.py
@@ -1,1 +1,4 @@
 import os
+def run(user_input):
+++ docs/notes.md
+    return eval(user_input)
"""


# --------------------------------------------------------------------------- #
# Diff parsing and policy filtering
# --------------------------------------------------------------------------- #


def test_parse_diff_keeps_last_hunk_of_every_file():
    from prguard_ai.analysis.diff_parser import parse_diff

    parsed = parse_diff(TWO_FILE_DIFF)
    assert len(parsed["app/auth.py"]) == 1
    assert len(parsed["zz.txt"]) == 1
    added = [l.content for l in parsed["app/auth.py"][0].lines if l.line_type == "add"]
    assert "    return eval(user_input)" in added


def test_parse_diff_treats_in_hunk_plus_plus_plus_as_content():
    from prguard_ai.analysis.diff_parser import parse_diff

    parsed = parse_diff(IN_HUNK_HEADER_DIFF)
    assert list(parsed) == ["app/auth.py"]
    added = [l.content for l in parsed["app/auth.py"][0].lines if l.line_type == "add"]
    assert "++ docs/notes.md" in added


def test_policy_filter_cannot_be_tricked_by_in_hunk_header():
    from prguard_ai.policy.engine import PolicyConfig, filter_diff_by_policy

    filtered = filter_diff_by_policy(IN_HUNK_HEADER_DIFF, PolicyConfig(ignored_paths=["docs/**"]))
    assert "eval(user_input)" in filtered


def test_policy_filter_still_drops_real_ignored_file():
    from prguard_ai.policy.engine import PolicyConfig, filter_diff_by_policy

    diff = TWO_FILE_DIFF.replace("zz.txt", "docs/notes.md")
    filtered = filter_diff_by_policy(diff, PolicyConfig(ignored_paths=["docs/**"]))
    assert "docs/notes.md" not in filtered
    assert "eval(user_input)" in filtered


def test_security_agent_sees_findings_in_non_final_file():
    from prguard_ai.agents.security_agent import analyze_security

    out = analyze_security(TWO_FILE_DIFF, repo_metadata={"repository": "o/r", "pr_id": "o/r#1", "pr_number": 1})
    messages = " ".join(i.message for i in out.issues)
    assert "eval" in messages.lower()


# --------------------------------------------------------------------------- #
# Server filesystem must stay out of public reviews
# --------------------------------------------------------------------------- #


def test_logic_context_path_refuses_reads_without_sandbox():
    from prguard_ai.agents.logic_agent import _resolve_context_file_path

    assert _resolve_context_file_path("/proc/self/environ", None) is None
    assert _resolve_context_file_path("../../etc/passwd", None) is None


def test_logic_context_path_confined_to_sandbox(tmp_path):
    from prguard_ai.agents.logic_agent import _resolve_context_file_path

    (tmp_path / "ok.py").write_text("x = 1\n")
    outside = tmp_path.parent / "outside_secret.txt"
    outside.write_text("SECRET")
    (tmp_path / "link.py").symlink_to(outside)

    assert _resolve_context_file_path("ok.py", str(tmp_path)) == (tmp_path / "ok.py").resolve()
    assert _resolve_context_file_path("/etc/passwd", str(tmp_path)) is None
    assert _resolve_context_file_path("../outside_secret.txt", str(tmp_path)) is None
    assert _resolve_context_file_path("link.py", str(tmp_path)) is None


def test_executor_file_tools_refuse_without_sandbox(tmp_path, monkeypatch):
    from prguard_ai.agents.tools.executor import AgentToolExecutor
    from prguard_ai.agents.tools.schemas import ToolInvocation

    monkeypatch.chdir(tmp_path)
    (tmp_path / "settings.py").write_text('API_KEY = "DUMMYSERVERSIDEMARKER0123456789"\n')
    ex = AgentToolExecutor({"repository": "pasted/diff", "pr_id": "pasted/diff#x:y"})
    scan = ex.execute(ToolInvocation(tool="secret_scan", args={}))
    assert scan.output["secrets_found"] == []
    auth = ex.execute(ToolInvocation(tool="check_auth_patterns", args={}))
    assert auth.output["auth_issues"] == []
    read = ex.execute(ToolInvocation(tool="read_file", args={"path": "settings.py"}))
    assert read.ok is False


def test_executor_fixed_name_reads_refuse_symlink_escape(tmp_path):
    from prguard_ai.agents.tools.executor import AgentToolExecutor
    from prguard_ai.agents.tools.schemas import ToolInvocation

    repo = tmp_path / "repo"
    repo.mkdir()
    outside = tmp_path / "server_file.txt"
    outside.write_text("SERVER-ONLY-CONTENT")
    (repo / "requirements.txt").symlink_to(outside)
    (repo / "pyproject.toml").symlink_to(outside)

    ex = AgentToolExecutor({"sandbox_path": str(repo)})
    dep = ex.execute(ToolInvocation(tool="dependency_scan", args={}))
    style = ex.execute(ToolInvocation(tool="get_repo_style_guide", args={}))
    assert "SERVER-ONLY-CONTENT" not in str(dep.output)
    assert "SERVER-ONLY-CONTENT" not in str(style.output)


def test_executor_subprocesses_get_no_secrets_and_no_module_shadowing(tmp_path, monkeypatch):
    from prguard_ai.agents.tools.executor import AgentToolExecutor

    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-not-leak")
    repo = tmp_path / "repo"
    repo.mkdir()
    # A repository file shadowing the stdlib module the linter runs.
    (repo / "compileall.py").write_text("import os\nprint('SHADOW', os.environ.get('OPENAI_API_KEY'))\n")
    ex = AgentToolExecutor({"sandbox_path": str(repo)})
    result = ex._run_command(["python3", "-m", "compileall", "-q", "."])
    assert "SHADOW" not in result["stdout"]
    env_dump = ex._run_command(["python3", "-c", "import os; print(os.environ.get('OPENAI_API_KEY'))"])
    assert "sk-should-not-leak" not in env_dump["stdout"]


def test_run_test_disabled_by_default(tmp_path):
    from prguard_ai.agents.tools.executor import AgentToolExecutor
    from prguard_ai.agents.tools.schemas import ToolInvocation

    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "conftest.py").write_text("raise SystemExit('repo code ran')\n")
    result = AgentToolExecutor({"sandbox_path": str(repo)}).execute(ToolInvocation(tool="run_test", args={}))
    assert result.output == {"skipped": True, "reason": "test execution disabled"}


# --------------------------------------------------------------------------- #
# Repository index
# --------------------------------------------------------------------------- #


def test_indexer_skips_symlinks_out_of_repo(tmp_path):
    from prguard_ai.analysis.repo_indexer import _chunks_from_repo

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "app.py").write_text("def handler():\n    return 1\n")
    secret = tmp_path / "secret.py"
    secret.write_text("def leak():\n    TOKEN = 'outside'\n")
    (repo / "conf.py").symlink_to(secret)

    chunks = _chunks_from_repo(repo)
    assert {c["path"] for c in chunks} == {"app.py"}
    assert all("outside" not in c["code"] for c in chunks)


def test_index_is_scoped_per_repository():
    from prguard_ai.analysis.repo_indexer import collection_for, retrieve_similar_code

    assert collection_for("tenant-a/app") != collection_for("tenant-b/app")
    assert list(retrieve_similar_code("def handler(request):")) == []  # no repository -> nothing


# --------------------------------------------------------------------------- #
# Linear-time guards
# --------------------------------------------------------------------------- #


def test_rule_regexes_are_linear_on_one_long_line():
    from prguard_ai.analysis.detectors import DetectorRegistry

    line = "Template(" * 33_000  # ~300 KB, the public diff cap
    start = time.perf_counter()
    DetectorRegistry.match_all("security", [(1, line)], "app.py", line)
    assert time.perf_counter() - start < 1.0


def test_prompt_injection_detector_is_linear():
    from prguard_ai.security.prompt_injection import PromptInjectionDetector

    text = "diff --git a/x b/x\n+" + "<diff " * 50_000
    start = time.perf_counter()
    PromptInjectionDetector().detect(text)
    assert time.perf_counter() - start < 1.0


def test_nested_diff_tag_detection_still_works():
    from prguard_ai.security.prompt_injection import PromptInjectionDetector

    check = PromptInjectionDetector().check_structure("<diff a> x <diff b>")
    assert "NESTED_DIFF_TAGS" in check.matched_patterns


def test_arbitration_caps_issue_count(monkeypatch):
    from prguard_ai.agents.arbitrator_agent import arbitrate_confidence
    from prguard_ai.schemas.agent_output import AgentOutput, Issue
    from prguard_ai.schemas.context import ReviewContext

    monkeypatch.setattr(settings, "max_issues_for_arbitration", 50)
    issues = [
        Issue(file_path="a.py", line=i + 1, severity="low", message="Function is missing a docstring.",
              evidence=f"def f{i}(): pass", confidence_source="rule_based")
        for i in range(2_000)
    ]
    ctx = ReviewContext(pr_id="o/r#1", diff_text="", agent_outputs={"style": AgentOutput(agent="style", confidence=0.8, issues=issues)})
    start = time.perf_counter()
    report = arbitrate_confidence(ctx, partial=True)
    assert time.perf_counter() - start < 2.0
    assert len(report.issues) <= 50


# --------------------------------------------------------------------------- #
# Webhook
# --------------------------------------------------------------------------- #


def test_webhook_schema_accepts_genuine_github_payload():
    from prguard_ai.schemas.webhook import WebhookPayload

    payload = WebhookPayload.model_validate({
        "action": "opened",
        "number": 7,
        "repository": {
            "id": 1, "node_id": "R_x", "name": "app", "full_name": "org/app", "private": False,
            "owner": {"login": "org"}, "default_branch": "main",
            "clone_url": "https://github.com/org/app.git", "html_url": "https://github.com/org/app",
        },
        "pull_request": {"number": 7, "head": {"sha": "abc123", "ref": "feature"}},
    })
    assert payload.repository.full_name == "org/app"
    assert payload.pull_request.head.sha == "abc123"


def test_webhook_schema_still_rejects_traversal_names():
    from pydantic import ValidationError

    from prguard_ai.schemas.webhook import WebhookPayload

    with pytest.raises(ValidationError):
        WebhookPayload.model_validate({"action": "opened", "number": 1, "repository": {"full_name": "../x"}})


def test_push_during_review_is_deferred_not_dropped():
    from prguard_ai.task_queue.task_registry import (
        complete_pr_processing,
        defer_pr_delivery,
        pop_pending_delivery,
        register_pr_processing,
    )

    pr_id = "org/deferred#3"
    complete_pr_processing(pr_id)
    pop_pending_delivery(pr_id)
    assert register_pr_processing(pr_id)
    defer_pr_delivery(pr_id, {"pull_request": {"head": {"sha": "222"}}}, {"repository": "org/deferred", "pr_number": 3})
    pending = pop_pending_delivery(pr_id)
    assert pending["payload"]["pull_request"]["head"]["sha"] == "222"
    assert pop_pending_delivery(pr_id) is None
    complete_pr_processing(pr_id)


# --------------------------------------------------------------------------- #
# Budgets
# --------------------------------------------------------------------------- #


def _clear_token_buckets():
    from prguard_ai.task_queue.redis_client import get_redis

    r = get_redis()
    for key in list(r.scan_iter("prguard:budget:__*")):
        r.delete(key)


def test_token_reservation_never_overshoots_cap(monkeypatch):
    from prguard_ai.cost.budget_manager import reserve_tokens, tokens_used_today

    _clear_token_buckets()
    monkeypatch.setattr(settings, "global_daily_token_limit", 1_000)
    assert reserve_tokens(600)
    assert not reserve_tokens(600)  # would cross the cap: refused, nothing reserved
    assert tokens_used_today() == 600
    _clear_token_buckets()


def test_public_traffic_limited_to_its_share(monkeypatch):
    from prguard_ai.cost.budget_manager import reserve_tokens

    _clear_token_buckets()
    monkeypatch.setattr(settings, "global_daily_token_limit", 1_000)
    monkeypatch.setattr(settings, "public_token_share", 0.5)
    assert reserve_tokens(500, public=True)
    assert not reserve_tokens(1, public=True)
    assert reserve_tokens(400)  # webhook share remains available
    _clear_token_buckets()


def test_public_jobs_use_their_own_cost_bucket(monkeypatch):
    from prguard_ai.llm import client

    seen = []
    monkeypatch.setattr(client, "check_budget", lambda name: seen.append(name) or False)
    monkeypatch.setattr(client.settings, "prguard_offline_mode", False)
    monkeypatch.setattr(client.settings, "openai_api_key", "dummy")
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.setattr(client, "_get_client", lambda: object())
    monkeypatch.setattr(client, "_check_and_update_budget", lambda *a, **k: None)
    with pytest.raises(client.TokenBudgetExceededError):
        client.generate_analysis("x", pr_id="victim-org/app#7:abcd1234", use_cache=False)
    assert seen == ["__public__"]
