"""Confidence arbitrator agent for PRGuard AI."""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Dict, Iterable, List

from prguard_ai.config.settings import settings
from prguard_ai.confidence.scoring_engine import (
    aggregate_confidence,
    aggregate_confidence_tier,
    confidence_breakdown,
)
from prguard_ai.schemas.agent_output import AgentOutput, Issue
from prguard_ai.schemas.pr_report import PullRequestReport
from prguard_ai.schemas.context import ReviewContext


# Agents that judge the same kind of problem (defects and vulnerabilities). Style
# rates naming and formatting, so its low-severity note on a line Security marks
# high is a different finding, not a different opinion.
_OVERLAPPING_SCOPE = {"security", "logic", "semgrep"}
_RANK = {"high": 3, "medium": 2, "low": 1}


def _severity_conflicts(outputs: Iterable[AgentOutput]) -> List[tuple[str, List[tuple[str, str]]]]:
    """Locations that two or more agents flagged with different severities.

    Agents have different scopes (style never reports injection), so one agent
    staying silent where another finds something is expected, not a conflict.
    A disagreement is only counted when two agents with overlapping scope
    (security, logic, semgrep) flag the same file and line at different severities.
    """
    by_location: Dict[tuple[str, int], List[tuple[str, str]]] = defaultdict(list)
    for output in outputs:
        if output.agent not in _OVERLAPPING_SCOPE:
            continue
        for issue in output.issues:
            by_location[(issue.file_path or "", issue.line)].append((output.agent, issue.severity.lower()))

    conflicts: List[tuple[str, List[tuple[str, str]]]] = []
    for (file_path, line), items in by_location.items():
        # Keep each agent's most severe rating at this location.
        worst: Dict[str, str] = {}
        for agent, severity in items:
            if _RANK.get(severity, 0) > _RANK.get(worst.get(agent, ""), 0):
                worst[agent] = severity
        if len(worst) > 1 and len(set(worst.values())) > 1:
            location = f"{file_path}:{line}" if file_path else f"line {line}"
            conflicts.append((location, sorted(worst.items())))
    return conflicts


def detect_agent_disagreements(outputs: Iterable[AgentOutput]) -> List[str]:
    """Same-location severity disagreements between agents, one sentence each."""
    return [
        f"Agents rate {location} differently ({', '.join(f'{agent}: {sev}' for agent, sev in items)})."
        for location, items in _severity_conflicts(outputs)
    ]


def _issue_tokens(issue: Issue) -> set[str]:
    text = f"{issue.file_path or ''} {issue.message} {issue.evidence}".lower()
    return {token for token in re.findall(r"[a-z0-9_]+", text) if len(token) > 2}


def _cached_tokens(issue: Issue, cache: dict | None) -> set[str]:
    if cache is None:
        return _issue_tokens(issue)
    key = id(issue)
    if key not in cache:
        cache[key] = _issue_tokens(issue)
    return cache[key]


def _issue_similarity(left: Issue, right: Issue, _tokens: dict | None = None) -> float:
    line_score = 0.0
    if (left.file_path or "") == (right.file_path or ""):
        distance = abs(left.line - right.line)
        line_score = 1.0 if distance == 0 else max(0.0, 1.0 - (distance / 5.0))

    left_tokens = _cached_tokens(left, _tokens)
    right_tokens = _cached_tokens(right, _tokens)
    if not left_tokens and not right_tokens:
        text_score = 0.0
    else:
        text_score = len(left_tokens & right_tokens) / max(len(left_tokens | right_tokens), 1)
    return (line_score * 0.55) + (text_score * 0.45)


def deduplicate_issues(issues: Iterable[Issue], threshold: float = 0.72, hard_loc_match: bool = False) -> List[Issue]:
    """Cluster semantically similar issues and keep the strongest representative.

    When ``hard_loc_match`` is enabled, issues sharing the same ``(file_path,
    line)`` are treated as one cluster even if their wording differs. This is
    used to consolidate deterministic Semgrep findings with LLM findings that
    point at the same location, preventing duplicate PR comments.
    """
    clusters: List[List[Issue]] = []
    tokens: dict = {}
    # Two issues can only reach `threshold` when they share a file and sit within
    # `window` lines (text similarity alone contributes at most 0.45). Index
    # clusters by (file, line) and only compare nearby ones; the result is the
    # same as the all-pairs scan, but linear instead of quadratic in issue count.
    if threshold > 0.45:
        window = int(5 * (1 - (threshold - 0.45) / 0.55)) + 1
        by_loc: dict = defaultdict(list)  # (file, line) -> [cluster index]
        for issue in issues:
            path = issue.file_path or ""
            candidates = sorted({
                idx for ln in range(issue.line - window, issue.line + window + 1)
                for idx in by_loc.get((path, ln), ())
            })
            placed = None
            for idx in candidates:
                cluster = clusters[idx]
                same_location = hard_loc_match and path == (cluster[0].file_path or "") and issue.line == cluster[0].line
                if same_location or any(_issue_similarity(issue, e, tokens) >= threshold for e in cluster):
                    placed = idx
                    break
            if placed is None:
                clusters.append([issue])
                placed = len(clusters) - 1
            else:
                clusters[placed].append(issue)
            if placed not in by_loc[(path, issue.line)]:
                by_loc[(path, issue.line)].append(placed)
    else:
        for issue in issues:
            for cluster in clusters:
                same_location = (
                    hard_loc_match
                    and (issue.file_path or "") == (cluster[0].file_path or "")
                    and issue.line == cluster[0].line
                )
                if same_location or any(_issue_similarity(issue, e, tokens) >= threshold for e in cluster):
                    cluster.append(issue)
                    break
            else:
                clusters.append([issue])

    severity_rank = {"high": 3, "medium": 2, "low": 1}
    merged: List[Issue] = []
    for cluster in clusters:
        cluster.sort(
            key=lambda item: (
                severity_rank.get(item.severity.lower(), 0),
                len(item.evidence),
                len(item.message),
            ),
            reverse=True,
        )
        winner = cluster[0].model_copy()
        if len(cluster) > 1:
            sources = sorted({item.confidence_source for item in cluster})
            winner.confidence_source = "+".join(sources)
            winner.message = f"{winner.message} ({len(cluster)} agents/findings corroborated this.)"
        merged.append(winner)

    return sorted(merged, key=lambda item: (item.file_path or "", item.line, item.severity))


def resolve_conflicts(outputs: Iterable[AgentOutput]) -> List[str]:
    """Alias kept for callers of the old API; same-location conflicts only."""
    return detect_agent_disagreements(outputs)


def aggregate_confidence_with_weights(outputs: Iterable[AgentOutput]) -> float:
    """Legacy numeric wrapper for internal metrics."""
    return aggregate_confidence(outputs)


def arbitrate_confidence(context: ReviewContext, partial: bool = False) -> PullRequestReport:
    """
    Aggregate agent outputs from context into a single pull request report.
    """
    outputs = list(context.agent_outputs.values())
    failed_outputs = [o for o in outputs if getattr(o, "error", None)]
    if partial:
        successful_outputs = [o for o in outputs if o not in failed_outputs]
    else:
        successful_outputs = outputs
        for output in failed_outputs:
            raise ValueError(f"Agent {output.agent} failed: {output.error}")

    failure_notes = [
        f"{output.agent} agent failed and was excluded from partial arbitration: {output.error}"
        for output in failed_outputs
    ]

    if not successful_outputs:
        report = PullRequestReport(
            overall_confidence=0.0,
            aggregate_tier=aggregate_confidence_tier([]),
            agent_outputs=outputs,
            issues=[],
            disagreements=failure_notes,
        )
        return report

    overall_confidence = aggregate_confidence_with_weights(successful_outputs)

    raw_issues: List[Issue] = [issue for output in successful_outputs for issue in output.issues]
    cap = settings.max_issues_for_arbitration
    if cap > 0 and len(raw_issues) > cap:
        # Keep the most severe findings; an unbounded list makes every later stage
        # (and the public response) grow with attacker-chosen diff size.
        rank = {"high": 3, "medium": 2, "low": 1}
        raw_issues = sorted(raw_issues, key=lambda i: -rank.get(i.severity, 0))[:cap]
    issues = deduplicate_issues(raw_issues, threshold=0.99, hard_loc_match=True)
    disagreements = detect_agent_disagreements(successful_outputs)

    report = PullRequestReport(
        overall_confidence=overall_confidence,
        aggregate_tier=aggregate_confidence_tier(successful_outputs),
        tier_breakdown=confidence_breakdown(raw_issues),
        agent_outputs=outputs,
        issues=issues,
        disagreements=failure_notes + disagreements,
    )
    return report


__all__ = [
    "arbitrate_confidence",
    "aggregate_confidence_with_weights",
    "deduplicate_issues",
    "detect_agent_disagreements",
    "resolve_conflicts",
]
