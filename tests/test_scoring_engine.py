"""Tests for the confidence scoring engine."""

from prguard_ai.confidence.scoring_engine import (
    aggregate_confidence,
    aggregate_confidence_tier,
    calculate_agent_confidence,
    compute_confidence_tier,
    ConfidenceTier,
)
from prguard_ai.schemas.agent_output import AgentOutput, Issue


def make_issue(severity: str, source: str) -> Issue:
    return Issue(
        line=1,
        severity=severity,
        message="msg",
        evidence="ev",
        confidence_source=source,
        verified=source == "rule_based",
    )


def test_calculate_agent_confidence_uses_weights():
    base = AgentOutput(agent="test", confidence=0.5, issues=[make_issue("low", "rule_based")])
    refined = calculate_agent_confidence(base)
    assert 0.5 < refined <= 1.0


def test_aggregate_confidence_handles_multiple_agents():
    outputs = [
        AgentOutput(agent="a", confidence=0.5, issues=[make_issue("high", "rule_based")]),
        AgentOutput(agent="b", confidence=0.4, issues=[make_issue("low", "inferred")]),
    ]
    score = aggregate_confidence(outputs)
    assert 0.0 <= score <= 1.0


def test_aggregate_confidence_empty():
    assert aggregate_confidence([]) == 0.3


def test_tier_high_for_verified_rule_based_findings():
    output = AgentOutput(
        agent="security",
        confidence=0.5,
        issues=[make_issue("high", "rule_based"), make_issue("medium", "rule_based")],
    )

    assert compute_confidence_tier(output) == ConfidenceTier.HIGH


def test_tier_low_for_unverified_inferred_findings():
    output = AgentOutput(
        agent="logic",
        confidence=0.5,
        issues=[Issue(line=1, severity="medium", message="x", evidence="y", confidence_source="inferred")],
    )

    assert compute_confidence_tier(output) == ConfidenceTier.LOW


def test_aggregate_tier_downgrades_unverified_high_severity():
    outputs = [
        AgentOutput(
            agent="security",
            confidence=0.5,
            issues=[Issue(line=1, severity="high", message="x", evidence="y", confidence_source="llm_reasoning")],
        )
    ]

    assert aggregate_confidence_tier(outputs) == ConfidenceTier.LOW


def test_aggregate_tier_high_when_top_findings_are_verified_despite_unverified_low_ones():
    # Verified high-severity findings should not be dragged to "medium" by an unverified style nit.
    outputs = [
        AgentOutput(
            agent="security",
            confidence=0.9,
            issues=[Issue(line=1, severity="high", message="x", evidence="y", confidence_source="llm_reasoning", verified=True)],
        ),
        AgentOutput(
            agent="style",
            confidence=0.5,
            issues=[Issue(line=9, severity="low", message="naming", evidence="z", confidence_source="llm_reasoning")],
        ),
    ]

    assert aggregate_confidence_tier(outputs) == ConfidenceTier.HIGH


def test_aggregate_tier_medium_for_partly_backed_medium_findings():
    outputs = [
        AgentOutput(
            agent="logic",
            confidence=0.6,
            issues=[
                Issue(line=1, severity="medium", message="a", evidence="y", confidence_source="rule_based"),
                Issue(line=2, severity="medium", message="b", evidence="y", confidence_source="llm_reasoning"),
            ],
        )
    ]

    assert aggregate_confidence_tier(outputs) == ConfidenceTier.MEDIUM


def test_aggregate_tier_counts_model_findings_corroborated_by_a_rule_on_the_same_line():
    outputs = [
        AgentOutput(
            agent="security",
            confidence=0.9,
            issues=[
                Issue(line=7, severity="high", message="SQL injection", evidence="q", confidence_source="rule_based", file_path="a.py"),
                Issue(line=7, severity="high", message="query built by concatenation", evidence="q", confidence_source="llm_reasoning", file_path="a.py"),
            ],
        )
    ]

    assert aggregate_confidence_tier(outputs) == ConfidenceTier.HIGH
