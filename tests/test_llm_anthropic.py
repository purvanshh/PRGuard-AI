"""Tests for the Claude (LLM_PROVIDER=anthropic) request shaping and response handling."""

from types import SimpleNamespace

from prguard_ai.config.settings import settings
from prguard_ai.llm.client import calculate_llm_cost, claude_complete, claude_request_kwargs


class _FakeMessages:
    def __init__(self, response):
        self.response = response
        self.request = None

    def create(self, **kwargs):
        self.request = kwargs
        return self.response


def _fake_client(response):
    messages = _FakeMessages(response)
    return SimpleNamespace(beta=SimpleNamespace(messages=messages)), messages


def _response(stop_reason="end_turn", text='{"issues": []}', stop_details=None):
    return SimpleNamespace(
        stop_reason=stop_reason,
        stop_details=stop_details,
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=text),
        ],
        usage=SimpleNamespace(
            input_tokens=100, cache_read_input_tokens=20, cache_creation_input_tokens=None, output_tokens=50,
        ),
    )


def test_claude_kwargs_use_effort_headroom_and_fallbacks(monkeypatch):
    monkeypatch.setattr(settings, "llm_reasoning_effort", "low")
    monkeypatch.setattr(settings, "llm_reasoning_headroom", 1000)
    kwargs = claude_request_kwargs("claude-opus-5-5", 500)
    assert kwargs["max_tokens"] == 1500
    assert kwargs["output_config"] == {"effort": "low"}
    assert kwargs["fallbacks"] == "default"
    assert "temperature" not in kwargs and "thinking" not in kwargs


def test_claude_kwargs_map_none_effort_and_skip_fallbacks_for_haiku(monkeypatch):
    monkeypatch.setattr(settings, "llm_reasoning_effort", "none")
    kwargs = claude_request_kwargs("claude-haiku-5-5", 500)
    assert kwargs["output_config"] == {"effort": "low"}
    assert "fallbacks" not in kwargs and "betas" not in kwargs


def test_claude_complete_returns_text_and_usage():
    client, messages = _fake_client(_response())
    text, tokens_in, tokens_out = claude_complete(client, "claude-opus-5-5", "review", 200, system="sys")
    assert text == '{"issues": []}'
    assert (tokens_in, tokens_out) == (120, 50)
    assert messages.request["system"] == "sys"
    assert messages.request["messages"] == [{"role": "user", "content": "review"}]


def test_claude_complete_refusal_returns_empty_text():
    details = SimpleNamespace(category="cyber", explanation="x")
    client, _ = _fake_client(_response(stop_reason="refusal", stop_details=details))
    text, _, _ = claude_complete(client, "claude-opus-5-5", "review", 200)
    assert text == ""


def test_claude_cost_uses_list_price_unless_overridden(monkeypatch):
    monkeypatch.setattr(settings, "llm_input_price_per_m", 0.0)
    monkeypatch.setattr(settings, "llm_output_price_per_m", 0.0)
    assert calculate_llm_cost("claude-opus-5-5", 1_000_000, 1_000_000) == 24.0
    monkeypatch.setattr(settings, "llm_input_price_per_m", 1.0)
    assert calculate_llm_cost("claude-opus-5-5", 1_000_000, 0) == 1.0


def test_active_key_follows_provider(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "anthropic")
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    assert settings.active_llm_api_key == "test-key"
    assert settings.active_llm_key_name == "ANTHROPIC_API_KEY"
