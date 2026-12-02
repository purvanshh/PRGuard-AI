"""Tiered confidence scoring for PRGuard AI."""

from __future__ import annotations

from enum import Enum
from typing import Dict, Iterable

from prguard_ai.schemas.agent_output import AgentOutput, Issue


class ConfidenceTier(str, Enum):
    """Human-readable confidence tiers with no fake decimal precision."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


TIER_TO_NUMERIC: Dict[ConfidenceTier, float] = {
    ConfidenceTier.HIGH: 0.9,
    ConfidenceTier.MEDIUM: 0.6,
    ConfidenceTier.LOW: 0.3,
}


class ConfidenceScorer:
    """Instance-based confidence scorer with injectable weights."""

    def __init__(self, source_weights: dict[str, float] | None = None, severity_weights: dict[str, float] | None = None):
        self.source_weights = source_weights or {
            "rule_based": 0.88,
            "llm_reasoning": 0.62,
            "refined": 0.72,
            "inferred": 0.38,
            "semgrep": 0.9,
        }
        self.severity_weights = severity_weights or {
            "high": 0.9,
            "medium": 0.72,
            "low": 0.45,
        }

    def estimate_confidence(self, issues: Iterable[Issue], *, empty_confidence: float, max_issue_bonus: float = 0.09) -> float:
        issues_list = list(issues)
        if not issues_list:
            return empty_confidence

        scores = []
        for issue in issues_list:
            source_score = (
                issue.source_weight_override
                if issue.source_weight_override is not None
                else self.source_weights.get(issue.confidence_source, 0.38)
            )
            severity_score = self.severity_weights.get(issue.severity.lower(), 0.45)
            verification_bonus = 0.04 if issue.verified else 0.0
            scores.append(min(1.0, (source_score + severity_score) / 2 + verification_bonus))

        issue_bonus = min(len(issues_list), 3) * (max_issue_bonus / 3.0)
        return max(0.0, min(1.0, sum(scores) / len(scores) + issue_bonus))


SOURCE_WEIGHTS: Dict[str, float] = {
    "rule_based": 0.88,
    "llm_reasoning": 0.62,
    "refined": 0.72,
    "inferred": 0.38,
    "semgrep": 0.9,
}
SEVERITY_WEIGHTS: Dict[str, float] = {
    "high": 0.9,
    "medium": 0.72,
    "low": 0.45,
}


def _counts(issues: Iterable[Issue]) -> dict[str, int]:
    items = list(issues)
    return {
        "total": len(items),
        "rule_based": sum(1 for issue in items if issue.confidence_source == "rule_based"),
        "semgrep": sum(1 for issue in items if issue.confidence_source == "semgrep"),
        "llm_reasoning": sum(1 for issue in items if issue.confidence_source == "llm_reasoning"),
        "inferred": sum(1 for issue in items if issue.confidence_source == "inferred"),
        "verified": sum(1 for issue in items if issue.verified),
    }


def confidence_breakdown(issues: Iterable[Issue]) -> dict[str, int]:
    return _counts(issues)


def compute_confidence_tier(agent_output: AgentOutput) -> ConfidenceTier:
    if not agent_output.issues:
        return ConfidenceTier.HIGH
    counts = _counts(agent_output.issues)
    total = max(counts["total"], 1)
    deterministic_ratio = (counts["rule_based"] + counts["semgrep"]) / total
    verified_ratio = counts["verified"] / total
    inferred_ratio = counts["inferred"] / total
    if deterministic_ratio > 0.5 and verified_ratio > 0.5:
        return ConfidenceTier.HIGH
    if inferred_ratio > 0.5 or verified_ratio < 0.2:
        return ConfidenceTier.LOW
    return ConfidenceTier.MEDIUM


_SEVERITY_RANK = {"high": 3, "medium": 2, "low": 1}


def _backed(issue: Issue) -> bool:
    """A finding is backed when a deterministic check raised it or a tool verified it."""
    return issue.verified or issue.confidence_source in ("rule_based", "semgrep")


def aggregate_confidence_tier(outputs: Iterable[AgentOutput]) -> ConfidenceTier:
    """How much of the review's evidence is checkable, judged on its most severe findings.

    HIGH: every finding at the top severity was raised by a rule/Semgrep, verified by a tool,
          or sits on a line a rule/Semgrep/tool also flagged.
    LOW: a high-severity finding rests on model reasoning alone, or almost nothing is backed.
    MEDIUM: otherwise.
    A tier, not a probability: these thresholds are not calibrated against outcomes.
    """
    outputs_list = list(outputs)
    if not outputs_list:
        return ConfidenceTier.LOW
    issues = [issue for output in outputs_list for issue in output.issues]
    if not issues:
        return ConfidenceTier.HIGH
    # A model finding is corroborated when a rule, Semgrep or a tool backs the same location.
    backed_locations = {(issue.file_path, issue.line) for issue in issues if _backed(issue)}

    def backed(issue: Issue) -> bool:
        return _backed(issue) or (issue.file_path, issue.line) in backed_locations

    top = max(_SEVERITY_RANK.get(issue.severity.lower(), 1) for issue in issues)
    top_issues = [issue for issue in issues if _SEVERITY_RANK.get(issue.severity.lower(), 1) == top]
    if all(backed(issue) for issue in top_issues):
        return ConfidenceTier.HIGH
    if top == _SEVERITY_RANK["high"]:
        return ConfidenceTier.LOW
    if sum(backed(issue) for issue in issues) / len(issues) < 0.2:
        return ConfidenceTier.LOW
    return ConfidenceTier.MEDIUM


def estimate_issue_confidence(
    issues: Iterable[Issue],
    *,
    empty_confidence: float,
    max_issue_bonus: float = 0.09,
) -> float:
    issues_list = list(issues)
    if not issues_list:
        return empty_confidence
    scores = []
    for issue in issues_list:
        source_score = (
            issue.source_weight_override
            if issue.source_weight_override is not None
            else SOURCE_WEIGHTS.get(issue.confidence_source, SOURCE_WEIGHTS["inferred"])
        )
        severity_score = SEVERITY_WEIGHTS.get(issue.severity.lower(), SEVERITY_WEIGHTS["low"])
        verification_bonus = 0.04 if issue.verified else 0.0
        scores.append(min(1.0, (source_score + severity_score) / 2 + verification_bonus))
    issue_bonus = min(len(issues_list), 3) * (max_issue_bonus / 3.0)
    return max(0.0, min(1.0, sum(scores) / len(scores) + issue_bonus))


def calculate_agent_confidence(output: AgentOutput) -> float:
    return TIER_TO_NUMERIC[compute_confidence_tier(output)]


def aggregate_confidence(outputs: Iterable[AgentOutput]) -> float:
    return TIER_TO_NUMERIC[aggregate_confidence_tier(outputs)]


__all__ = [
    "ConfidenceTier",
    "ConfidenceScorer",
    "aggregate_confidence",
    "aggregate_confidence_tier",
    "calculate_agent_confidence",
    "compute_confidence_tier",
    "confidence_breakdown",
    "estimate_issue_confidence",
]
