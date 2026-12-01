"""Tests for GPT-5 request shaping and JSON-object response parsing."""

from prguard_ai.config.settings import settings
from prguard_ai.llm.client import build_completion_kwargs, is_reasoning_model, parse_agent_issues


def test_reasoning_model_detection():
    assert is_reasoning_model("gpt-5.4-mini")
    assert is_reasoning_model("o4-mini")
    assert not is_reasoning_model("deepseek-chat")
    assert not is_reasoning_model("gpt-4.1-mini")


def test_reasoning_kwargs_use_max_completion_tokens(monkeypatch):
    monkeypatch.setattr(settings, "llm_reasoning_effort", "low")
    monkeypatch.setattr(settings, "llm_reasoning_headroom", 1000)
    kwargs = build_completion_kwargs("gpt-5.4-mini", 500, temperature=0.0)
    assert "max_tokens" not in kwargs
    assert "temperature" not in kwargs
    assert kwargs["reasoning_effort"] == "low"
    assert kwargs["max_completion_tokens"] == 1500


def test_reasoning_none_allows_temperature(monkeypatch):
    monkeypatch.setattr(settings, "llm_reasoning_effort", "none")
    kwargs = build_completion_kwargs("gpt-5.4-mini", 500, temperature=0.0)
    assert kwargs == {"max_completion_tokens": 500, "reasoning_effort": "none", "temperature": 0.0}


def test_legacy_model_kwargs():
    assert build_completion_kwargs("deepseek-chat", 300, 0.1) == {"max_tokens": 300, "temperature": 0.1}


def test_parse_agent_issues_accepts_wrapped_object():
    raw = '{"issues": [{"line": 3, "severity": "HIGH", "message": "SQL injection", "evidence": "q + id"}]}'
    issues = parse_agent_issues(raw)
    assert len(issues) == 1
    assert issues[0].severity == "high"
    assert issues[0].confidence_source == "llm_reasoning"


def test_parse_agent_issues_accepts_empty_object_and_bad_line():
    assert parse_agent_issues("{}") == []
    issues = parse_agent_issues('{"findings": [{"line": "n/a", "severity": "low", "message": "m"}]}')
    assert issues[0].line == 1


def test_parse_agent_issues_still_accepts_arrays():
    raw = '[{"line": 1, "severity": "low", "message": "x", "evidence": "y", "confidence_source": "rule_based"}]'
    assert parse_agent_issues(raw)[0].confidence_source == "rule_based"
