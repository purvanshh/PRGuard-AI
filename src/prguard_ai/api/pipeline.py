"""Synchronous, single-process review pipeline used by the public web API.

The GitHub-webhook path fans work out over Celery. The public API instead runs
the same agents in a small thread pool inside the web process so the service
can be deployed as one container (e.g. a Hugging Face Space) with no broker.
"""

from __future__ import annotations

import html
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable, Dict, List

from prguard_ai.agents.arbitrator_agent import arbitrate_confidence
from prguard_ai.agents.coordinator import CoordinatorAgent
from prguard_ai.agents.logic_agent import analyze_logic
from prguard_ai.agents.security_agent import analyze_security
from prguard_ai.agents.style_agent import analyze_style
from prguard_ai.analysis.diff_parser import extract_changed_files
from prguard_ai.config.settings import settings
from prguard_ai.schemas.agent_output import AgentOutput
from prguard_ai.schemas.context import DialogueTurn, ReviewContext

logger = logging.getLogger(__name__)

EventCallback = Callable[[Dict[str, Any]], None]

AGENTS: Dict[str, Callable[..., AgentOutput]] = {
    "security": analyze_security,
    "logic": analyze_logic,
    "style": analyze_style,
}

_SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def _issue_key(issue: Dict[str, Any]) -> tuple:
    return (issue.get("file_path"), issue.get("line"), issue.get("message"))


def _clean_issue(issue: Dict[str, Any], agent: str | None) -> Dict[str, Any]:
    cleaned = dict(issue)
    # Issues are HTML-escaped for GitHub comments; the web client renders text safely itself.
    for field in ("message", "evidence"):
        if isinstance(cleaned.get(field), str):
            cleaned[field] = html.unescape(cleaned[field])
    cleaned["agent"] = agent or "unknown"
    cleaned.pop("source_weight_override", None)
    return cleaned


def _run_agent(name: str, diff_text: str, repo_metadata: Dict[str, Any]) -> AgentOutput:
    try:
        return AGENTS[name](diff_text, repo_metadata=dict(repo_metadata))
    except Exception as exc:  # pragma: no cover - defensive; agents already catch most errors
        logger.exception("Public review: %s agent failed", name)
        return AgentOutput(agent=name, confidence=0.0, llm_skipped=True, error=str(exc))


def run_review(
    diff_text: str,
    repo_metadata: Dict[str, Any],
    on_event: EventCallback | None = None,
) -> Dict[str, Any]:
    """Run style/logic/security agents in parallel, moderate, and arbitrate."""
    emit = on_event or (lambda _event: None)
    started = time.perf_counter()
    pr_id = repo_metadata["pr_id"]

    outputs: Dict[str, AgentOutput] = {}
    timings: Dict[str, float] = {}
    for name in AGENTS:
        emit({"stage": name, "status": "running"})

    with ThreadPoolExecutor(max_workers=len(AGENTS), thread_name_prefix="prguard-agent") as pool:
        futures = {}
        for name in AGENTS:
            t0 = time.perf_counter()
            futures[pool.submit(_run_agent, name, diff_text, repo_metadata)] = (name, t0)
        for future in as_completed(futures):
            name, t0 = futures[future]
            output = future.result()
            outputs[name] = output
            timings[name] = round(time.perf_counter() - t0, 2)
            emit(
                {
                    "stage": name,
                    "status": "failed" if output.error else "done",
                    "issues": len(output.issues),
                    "seconds": timings[name],
                    "llm_skipped": output.llm_skipped,
                }
            )

    ctx = ReviewContext(
        pr_id=pr_id,
        diff_text=diff_text,
        repo_metadata=repo_metadata,
        agent_outputs=outputs,
        round=1,
    )

    emit({"stage": "coordinator", "status": "running"})
    guidance = CoordinatorAgent.moderate_round(ctx)
    notes: List[str] = list(guidance.get("critiques", [])) + list(guidance.get("steering_questions", []))
    for note in notes:
        ctx.dialogue.append(DialogueTurn(speaker="coordinator", message=note))
    emit({"stage": "coordinator", "status": "done", "notes": len(notes)})

    emit({"stage": "arbitrator", "status": "running"})
    report = arbitrate_confidence(ctx, partial=True)
    emit({"stage": "arbitrator", "status": "done", "issues": len(report.issues)})

    agent_by_issue: Dict[tuple, str] = {}
    agents_by_location: Dict[tuple, set] = {}
    for name, output in outputs.items():
        for issue in output.issues:
            agent_by_issue.setdefault(_issue_key(issue.model_dump()), name)
            agents_by_location.setdefault((issue.file_path, issue.line), set()).add(name)

    def _attribute(issue) -> str | None:
        exact = agent_by_issue.get(_issue_key(issue.model_dump()))
        if exact:
            return exact
        # Deduplicated findings get a merged message; fall back to location.
        names = agents_by_location.get((issue.file_path, issue.line), set())
        if len(names) == 1:
            return next(iter(names))
        return "multiple" if names else None

    issues = [_clean_issue(issue.model_dump(mode="json"), _attribute(issue)) for issue in report.issues]
    issues.sort(key=lambda i: (_SEVERITY_ORDER.get(i.get("severity", "low"), 3), i.get("file_path") or "", i.get("line", 0)))

    agents_summary = [
        {
            "agent": name,
            "confidence": round(output.confidence, 3),
            "issues": len(output.issues),
            "seconds": timings.get(name),
            "llm_skipped": output.llm_skipped,
            "error": output.error,
            "trace": [html.unescape(t) for t in output.reasoning_trace[-8:]],
        }
        for name, output in sorted(outputs.items(), key=lambda kv: list(AGENTS).index(kv[0]))
    ]

    return {
        "pr_id": pr_id,
        "model": settings.llm_model,
        "files_changed": extract_changed_files(diff_text),
        "overall_confidence": round(report.overall_confidence, 3),
        "tier": report.aggregate_tier.value,
        "tier_breakdown": report.tier_breakdown,
        "stats": report.summary_stats(),
        "issues": issues,
        "agents": agents_summary,
        "disagreements": [html.unescape(d) for d in report.disagreements],
        "coordinator_notes": notes,
        "markdown": report.to_markdown(),
        "duration_seconds": round(time.perf_counter() - started, 2),
    }


__all__ = ["run_review", "AGENTS"]
