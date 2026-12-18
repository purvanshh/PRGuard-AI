"""LLM client utilities for PRGuard AI."""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from typing import Any, Dict, Tuple

import anthropic
import openai

from pydantic import BaseModel

from prguard_ai.config.settings import LLM_PROVIDERS, settings
from prguard_ai.observability.logging import log_llm_usage
from prguard_ai.observability.metrics import LLM_TOKENS_USED
from prguard_ai.observability.tracing import get_tracer
from prguard_ai.cost.budget_manager import (
    GLOBAL_BUCKET,
    add_usage,
    check_budget,
    check_global_budget,
    check_token_budget,
    reconcile_tokens,
    reserve_tokens,
    PUBLIC_COST_BUCKET,
)
from prguard_ai.reliability.circuit_breaker import llm_breaker, CircuitBreakerError
from prguard_ai.schemas.agent_output import AgentOutput, Issue
from prguard_ai.task_queue.redis_client import get_redis, RedisClientError
from prguard_ai.llm.token_budget import TokenBudget
from prguard_ai.llm.model_router import model_router, semantic_cache
import redis

logger = logging.getLogger(__name__)


class TokenBudgetExceededError(Exception):
    """Exception raised when LLM token or cost budget is exceeded."""


class LLMOutputError(Exception):
    """Exception raised when LLM output fails Pydantic validation."""


MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = 2
DEFAULT_MODEL = settings.llm_model

MAX_TOKENS_PER_REQUEST = settings.max_tokens_per_request
MAX_TOKENS_PER_PR = settings.max_tokens_per_pr

_PR_TOKEN_USAGE: Dict[str, int] = {}
_LOCK = threading.Lock()
_TRACER = get_tracer("llm")


class LLMIssueResponse(BaseModel):
    issues: list[Issue]


class LLMRefineResponse(BaseModel):
    refined_issues: list[Issue]
    new_findings: list[Issue]
    dropped_findings: list[int]


class LLMCoordinatorResponse(BaseModel):
    critiques: dict[str, str]


def is_reasoning_model(model: str) -> bool:
    """GPT-5 and o-series models use max_completion_tokens and reasoning_effort."""
    m = model.lower().rsplit("/", 1)[-1]
    return m.startswith(("gpt-5", "o1", "o3", "o4"))


def build_completion_kwargs(
    model: str,
    max_tokens: int,
    temperature: float | None = None,
) -> Dict[str, Any]:
    """Return token/sampling kwargs appropriate for the target model family."""
    if not is_reasoning_model(model):
        kwargs: Dict[str, Any] = {"max_tokens": max_tokens}
        if temperature is not None:
            kwargs["temperature"] = temperature
        return kwargs

    effort = (settings.llm_reasoning_effort or "").strip().lower()
    kwargs = {"max_completion_tokens": max_tokens}
    if effort and effort != "none":
        kwargs["reasoning_effort"] = effort
        kwargs["max_completion_tokens"] = max_tokens + max(0, settings.llm_reasoning_headroom)
    else:
        kwargs["reasoning_effort"] = "none"
        # Sampling controls are only accepted when reasoning is disabled.
        if temperature is not None:
            kwargs["temperature"] = temperature
    return kwargs


def system_prompt() -> str:
    return (
        "You are PRGuard, a precise senior code reviewer. "
        "Respond only with valid JSON as instructed by the user message. "
        "When the instructions ask for a JSON array of issues, return an object "
        'of the form {"issues": [...]} instead.'
    )


# --- Claude (LLM_PROVIDER=anthropic) -------------------------------------------------

# Models that take server-side refusal fallbacks (beta). On a safety decline the API
# re-runs the request on a fallback model inside the same call.
_CLAUDE_FALLBACK_MODELS = {
    "claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5",
}
_CLAUDE_FALLBACK_BETA = "server-side-fallback-2026-07-01"
_CLAUDE_EFFORTS = {"low", "medium", "high", "xhigh", "max"}

# USD per 1M tokens (input, output), used when LLM_*_PRICE_PER_M are left at 0.
_CLAUDE_PRICES = {
    "claude-fable-5-2": (8.0, 40.0),
    "claude-opus-5-5": (4.0, 20.0),
    "claude-opus-5": (5.0, 25.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-sonnet-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
}


def is_claude_model(model: str) -> bool:
    return model.lower().startswith("claude-")


def claude_request_kwargs(model: str, max_tokens: int) -> Dict[str, Any]:
    """Request kwargs for a Claude model.

    Current Claude models think adaptively and reject sampling parameters, so no
    temperature is sent; depth is set with effort instead. Thinking tokens count
    against max_tokens, so the reasoning headroom is added on top of the answer budget.
    """
    kwargs: Dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens + max(0, settings.llm_reasoning_headroom),
    }
    effort = (settings.llm_reasoning_effort or "").strip().lower()
    if effort == "none" or not effort:
        effort = "low"
    legacy = model.startswith(("claude-3", "claude-haiku-4", "claude-sonnet-4-5"))
    if effort in _CLAUDE_EFFORTS and not legacy:
        kwargs["output_config"] = {"effort": effort}
    if model in _CLAUDE_FALLBACK_MODELS:
        kwargs["betas"] = [_CLAUDE_FALLBACK_BETA]
        kwargs["fallbacks"] = "default"
    return kwargs


def claude_complete(
    client: anthropic.Anthropic,
    model: str,
    prompt: str,
    max_tokens: int,
    system: str | None = None,
) -> Tuple[str, int, int]:
    """Send one prompt to Claude; return (text, input_tokens, output_tokens)."""
    request: Dict[str, Any] = {
        **claude_request_kwargs(model, max_tokens),
        "messages": [{"role": "user", "content": prompt}],
    }
    if system:
        request["system"] = system
    response = client.beta.messages.create(**request)
    if response.stop_reason == "refusal":
        category = getattr(response.stop_details, "category", None) if response.stop_details else None
        logger.warning("Claude declined the request (model=%s, category=%s)", model, category)
        text = ""
    else:
        if response.stop_reason == "max_tokens":
            logger.warning("Claude hit max_tokens (model=%s); output may be truncated", model)
        text = "".join(block.text for block in response.content if block.type == "text")
    usage = response.usage
    input_tokens = (
        (usage.input_tokens or 0)
        + (usage.cache_read_input_tokens or 0)
        + (usage.cache_creation_input_tokens or 0)
    )
    return text, input_tokens, usage.output_tokens or 0


class LLMClient:
    def __init__(
        self,
        token_budget: TokenBudget | None = None,
        max_tokens: int = 2048,
        temperature: float = 0.1,
    ):
        self.provider = settings.llm_provider
        self.model = settings.llm_model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.token_budget = token_budget
        self.call_count = 0

        if self.provider not in LLM_PROVIDERS:
            raise ValueError(f"Unknown LLM provider: {self.provider}")
        # Build the SDK client only when a key is configured: openai>=3 rejects an empty key at
        # construction, and agents must still start (rules-only) on a server without one.
        self.client: openai.OpenAI | anthropic.Anthropic | None = (
            _new_client() if settings.active_llm_api_key else None
        )

    def _require_client(self) -> Any:
        if self.client is None:
            raise RuntimeError(f"{settings.active_llm_key_name} is not configured.")
        return self.client

    def _get_model(self) -> str:
        return self.model

    def generate(
        self,
        prompt: str,
        max_tokens: int | None = None,
        **kwargs,
    ) -> str:
        if self.token_budget and not self.token_budget.check_and_consume(max_tokens or self.max_tokens):
            raise TokenBudgetExceededError("Budget exhausted")

        if self.provider == "anthropic":
            text, _, _ = claude_complete(
                self._require_client(), self._get_model(), prompt,
                max_tokens or self.max_tokens, system="You are a code review agent.",
            )
            self.call_count += 1
            return text

        try:
            response = self._require_client().chat.completions.create(
                model=self._get_model(),
                messages=[
                    {"role": "system", "content": "You are a code review agent."},
                    {"role": "user", "content": prompt},
                ],
                **build_completion_kwargs(self._get_model(), max_tokens or self.max_tokens, self.temperature),
                **kwargs,
            )
            self.call_count += 1
            return response.choices[0].message.content or ""
        except openai.RateLimitError:
            logger.warning("LLM rate limit hit (provider=%s)", self.provider)
            raise
        except openai.OpenAIError as e:
            logger.error(f"LLM API error: {type(e).__name__}: {e}")
            logger.error(f"  Provider: {self.provider}")
            logger.error(f"  Model: {self._get_model()}")
            raise

    def generate_analysis(
        self,
        prompt: str,
        response_schema: type[BaseModel] = LLMIssueResponse,
        model: str | None = None,
    ) -> BaseModel:
        model = model or self.model
        if self.provider == "anthropic":
            try:
                return self._fallback_json_mode(prompt, response_schema)
            except Exception as e:
                raise LLMOutputError(f"Claude JSON output failed validation: {e}") from e
        try:
            response = self._require_client().beta.chat.completions.parse(
                model=model,
                messages=[
                    {"role": "system", "content": "You are a code review agent."},
                    {"role": "user", "content": prompt},
                ],
                response_format=response_schema,
                **build_completion_kwargs(model, self.max_tokens, self.temperature),
            )
            self.call_count += 1
            return response.choices[0].message.parsed
        except Exception as e:
            logger.error(f"Structured output failed: {e}")
            try:
                return self._fallback_json_mode(prompt, response_schema)
            except Exception as fallback_err:
                raise LLMOutputError(
                    f"Both structured output and JSON fallback failed: {e}, {fallback_err}"
                ) from fallback_err

    def _fallback_json_mode(
        self,
        prompt: str,
        response_schema: type[BaseModel],
    ) -> BaseModel:
        schema_json = response_schema.model_json_schema()
        augmented_prompt = (
            f"{prompt}\n\nRespond with JSON matching this schema:\n{schema_json}"
        )
        if self.provider == "anthropic":
            text, _, _ = claude_complete(
                self._require_client(), self.model, augmented_prompt, self.max_tokens,
                system="You are a code review agent. Respond only with valid JSON.",
            )
            self.call_count += 1
            return response_schema.model_validate_json(_strip_markdown_fence(text))
        response = self._require_client().chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": augmented_prompt}],
            response_format={"type": "json_object"},
            **build_completion_kwargs(self.model, self.max_tokens, self.temperature),
        )
        raw = response.choices[0].message.content
        return response_schema.model_validate_json(raw)


class LLMOutputValidator:
    def validate(self, raw_response: str, expected_schema: type[BaseModel]) -> bool:
        from prguard_ai.security.prompt_injection import PromptInjectionDetector

        if not raw_response.strip():
            return False
        detector = PromptInjectionDetector()
        check = detector.detect(raw_response)
        if not check.clean:
            logger.warning(
                "LLM output contains injection patterns: %s", check.matched_patterns
            )
            return False
        try:
            expected_schema.model_validate_json(raw_response)
            return True
        except Exception:
            return False

    def sanitize_for_github(self, text: str) -> str:
        patterns = [
            (r'ghp_[a-zA-Z0-9]{36}', '[REDACTED_GH_TOKEN]'),
            (r'sk-[a-zA-Z0-9]{20,}', '[REDACTED_API_KEY]'),
            (r'[a-zA-Z0-9]{32,}', '[REDACTED_KEY]'),
        ]
        sanitized = text
        for pattern, replacement in patterns:
            sanitized = re.sub(pattern, replacement, sanitized)
        return sanitized


def _strip_markdown_fence(raw: str) -> str:
    if not raw or not raw.strip():
        return ""
    stripped = raw.strip()
    if not stripped.startswith("```"):
        return stripped
    first_newline = stripped.find("\n")
    last_fence = stripped.rfind("```")
    if first_newline == -1 or last_fence <= first_newline:
        return stripped
    return stripped[first_newline + 1 : last_fence].strip()


def parse_agent_issues(raw: str) -> list[Issue]:
    """Parse and validate an LLM issue array with the public Issue schema."""
    stripped = _strip_markdown_fence(raw)
    if not stripped:
        return []
    data = json.loads(stripped)
    if isinstance(data, dict):
        # JSON mode forces an object; accept {"issues": [...]} and similar wrappers.
        for key in ("issues", "findings", "results", "vulnerabilities", "items"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
        else:
            lists = [v for v in data.values() if isinstance(v, list)]
            if len(lists) == 1:
                data = lists[0]
            elif not data or {"line", "message"} <= set(data):
                data = [data] if data else []
    if not isinstance(data, list):
        raise ValueError("Expected LLM JSON array response.")
    issues: list[Issue] = []
    for item in data:
        if isinstance(item, dict):
            item = dict(item)
            try:
                item["line"] = max(1, int(item.get("line") or 1))
            except (TypeError, ValueError):
                item["line"] = 1
            item.setdefault("evidence", "")
            item.setdefault("confidence_source", "llm_reasoning")
        issues.append(Issue.validate_and_sanitize(item))
    return issues


def parse_agent_output(raw: str) -> AgentOutput:
    """Parse and validate a complete structured agent response."""
    stripped = _strip_markdown_fence(raw)
    if not stripped:
        return AgentOutput(agent="unknown", confidence=0.0)
    data = json.loads(stripped)
    if not isinstance(data, dict):
        raise ValueError("Expected LLM JSON object response.")
    return AgentOutput.model_validate(data)


def calculate_llm_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    prompt_rate = settings.llm_input_price_per_m / 1_000_000
    completion_rate = settings.llm_output_price_per_m / 1_000_000

    m = model.lower()
    if m in _CLAUDE_PRICES and not (settings.llm_input_price_per_m or settings.llm_output_price_per_m):
        input_price, output_price = _CLAUDE_PRICES[m]
        prompt_rate = input_price / 1_000_000
        completion_rate = output_price / 1_000_000
    if "deepseek" in m:
        prompt_rate = 0.5 / 1_000_000
        completion_rate = 2.0 / 1_000_000

    cost = prompt_tokens * prompt_rate + completion_tokens * completion_rate
    return float(round(cost, 6))


def _client_kwargs() -> Dict[str, Any]:
    provider = settings.llm_provider
    kwargs: Dict[str, Any] = {"api_key": settings.active_llm_api_key, "timeout": 120.0, "max_retries": 1}
    if settings.llm_base_url:
        kwargs["base_url"] = settings.llm_base_url
    elif provider == "deepseek":
        kwargs["base_url"] = "https://api.deepseek.com/v1"
    return kwargs


def _new_client() -> openai.OpenAI | anthropic.Anthropic:
    if settings.llm_provider == "anthropic":
        kwargs: Dict[str, Any] = {
            "api_key": settings.anthropic_api_key, "timeout": 120.0, "max_retries": 1,
        }
        if settings.llm_base_url:
            kwargs["base_url"] = settings.llm_base_url
        return anthropic.Anthropic(**kwargs)
    return openai.OpenAI(**_client_kwargs())


_CLIENT_SINGLETON: openai.OpenAI | anthropic.Anthropic | None = None


def _get_client() -> Any:
    global _CLIENT_SINGLETON
    provider = settings.llm_provider
    if provider not in LLM_PROVIDERS:
        raise RuntimeError(f"Unknown LLM provider: {provider}")
    if not settings.active_llm_api_key:
        raise RuntimeError(f"{settings.active_llm_key_name} is not configured.")
    if _CLIENT_SINGLETON is None:
        with _LOCK:
            if _CLIENT_SINGLETON is None:
                _CLIENT_SINGLETON = _new_client()
    return _CLIENT_SINGLETON


def _check_and_update_budget(pr_id: str | None, requested_tokens: int) -> None:
    if pr_id is None:
        return
    try:
        r = get_redis()
        key = f"pr:{pr_id}:token_usage"
        with r.pipeline() as pipe:
            while True:
                try:
                    pipe.watch(key)
                    used_val = pipe.get(key)
                    used = int(used_val) if used_val is not None else 0
                    if used >= settings.max_tokens_per_pr:
                        raise TokenBudgetExceededError("Token budget for this PR has been exhausted.")
                    allowed = requested_tokens
                    remaining = settings.max_tokens_per_pr - used
                    if allowed > remaining:
                        allowed = remaining
                    pipe.multi()
                    pipe.incrby(key, allowed)
                    pipe.expire(key, 3600)
                    pipe.execute()
                    break
                except (redis.WatchError, redis.exceptions.WatchError):
                    continue
    except (redis.RedisError, RedisClientError, Exception) as exc:
        if isinstance(exc, TokenBudgetExceededError):
            raise
        logger.warning("Redis is unavailable for token budget tracking; falling back to in-memory: %s", exc)
        with _LOCK:
            used = _PR_TOKEN_USAGE.get(pr_id, 0)
            if used >= settings.max_tokens_per_pr:
                raise TokenBudgetExceededError("Token budget for this PR has been exhausted.")
            allowed = requested_tokens
            remaining = settings.max_tokens_per_pr - used
            if allowed > remaining:
                allowed = remaining
            _PR_TOKEN_USAGE[pr_id] = used + allowed


def generate_analysis(
    prompt: str,
    model: str = DEFAULT_MODEL,
    max_tokens: int = 512,
    temperature: float = 0.0,
    pr_id: str | None = None,
    agent: str = "unknown",
    use_cache: bool = True,
    expect_json: bool = True,
) -> Tuple[str, Dict[str, Any]]:
    offline_mode = settings.prguard_offline_mode
    provider = settings.llm_provider
    api_key = settings.active_llm_api_key
    route = model_router.route(agent, prompt)
    if model == DEFAULT_MODEL:
        model = route.model
    max_tokens = min(max_tokens, route.max_tokens)

    if use_cache:
        cached = semantic_cache.get(f"{agent}:{prompt}")
        if cached is not None:
            return cached

    if offline_mode or not api_key or "PYTEST_CURRENT_TEST" in os.environ:
        if offline_mode:
            logger.info("Offline mode enabled; returning stub response from generate_analysis.")
        elif not api_key:
            logger.warning(f"API key not set for provider {provider}; returning offline stub response.")
        else:
            logger.info("Detected pytest run; skipping external API call and returning stub response.")
        meta: Dict[str, Any] = {
            "model": "offline-stub",
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "pr_id": pr_id,
            "agent": agent,
            "route_complexity": route.complexity,
            "cache_hit": False,
        }
        return "[]", meta

    _get_client()

    requested = min(max_tokens, settings.max_tokens_per_request)
    # Charge the prompt as well as the completion: every agent prompt embeds the
    # whole diff, so the prompt is where almost all of the tokens are.
    estimated_prompt = (len(system_prompt()) + len(prompt)) // 3
    reservation = estimated_prompt + requested
    _check_and_update_budget(pr_id, reservation)

    repo_name: str | None = None
    is_public = False
    if pr_id and "#" in pr_id:
        prefix, rest = pr_id.split("#", 1)
        # Public-API jobs carry a ':<job>' suffix. They get their own cost bucket so
        # an anonymous caller can never drain an installed repository's allocation.
        is_public = ":" in rest
        repo_name = PUBLIC_COST_BUCKET if is_public else prefix
    if repo_name and not check_budget(repo_name):
        raise TokenBudgetExceededError("LLM cost budget exceeded")
    if not check_global_budget():
        raise TokenBudgetExceededError("Global daily LLM cost budget exceeded")
    if not check_token_budget() or not reserve_tokens(reservation, public=is_public):
        raise TokenBudgetExceededError("Global daily LLM token budget exceeded")
    try:
        return _call_with_retries(
            model, prompt, requested, temperature, expect_json, pr_id, agent, route, repo_name,
            reservation, is_public,
        )
    except BaseException:
        reconcile_tokens(reservation, 0, public=is_public)
        raise


def _openai_call(
    client: openai.OpenAI,
    model: str,
    prompt: str,
    requested: int,
    temperature: float,
    expect_json: bool,
) -> Tuple[str, Dict[str, int]]:
    request_kwargs: Dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt()},
            {"role": "user", "content": prompt},
        ],
        **build_completion_kwargs(model, requested, temperature),
    }
    if expect_json:
        request_kwargs["response_format"] = {"type": "json_object"}
    response = llm_breaker.call(client.chat.completions.create, **request_kwargs)
    message = response.choices[0].message.content or ""
    usage_obj = response.usage
    return message, {
        "prompt_tokens": usage_obj.prompt_tokens if usage_obj else 0,
        "completion_tokens": usage_obj.completion_tokens if usage_obj else 0,
        "total_tokens": usage_obj.total_tokens if usage_obj else 0,
    }


def _call_with_retries(
    model: str,
    prompt: str,
    requested: int,
    temperature: float,
    expect_json: bool,
    pr_id: str | None,
    agent: str,
    route: Any,
    repo_name: str | None,
    reservation: int,
    is_public: bool,
) -> Tuple[str, Dict[str, Any]]:

    last_error: Exception | None = None
    with _TRACER.start_as_current_span("llm_call") as span:
        span.set_attribute("llm.model", model)
        if pr_id:
            span.set_attribute("pr.id", pr_id)
        for attempt in range(1, MAX_RETRIES + 1):
            span.set_attribute("llm.attempt", attempt)
            try:
                client = _get_client()
                if settings.llm_provider == "anthropic":
                    message, in_tok, out_tok = llm_breaker.call(
                        claude_complete, client, model, prompt, requested, system_prompt(),
                    )
                    usage = {
                        "prompt_tokens": in_tok,
                        "completion_tokens": out_tok,
                        "total_tokens": in_tok + out_tok,
                    }
                else:
                    message, usage = _openai_call(client, model, prompt, requested, temperature, expect_json)
                meta = {
                    "model": model,
                    "prompt_tokens": usage.get("prompt_tokens", 0),
                    "completion_tokens": usage.get("completion_tokens", 0),
                    "total_tokens": usage.get("total_tokens", 0),
                    "pr_id": pr_id,
                    "agent": agent,
                    "route_complexity": route.complexity,
                    "cache_hit": False,
                }

                total_tokens = int(meta["total_tokens"])
                prompt_tokens = int(meta["prompt_tokens"])
                completion_tokens = int(meta["completion_tokens"])
                span.set_attribute("llm.prompt_tokens", prompt_tokens)
                span.set_attribute("llm.completion_tokens", completion_tokens)
                span.set_attribute("llm.total_tokens", total_tokens)

                estimated_cost = calculate_llm_cost(model, prompt_tokens, completion_tokens)
                if pr_id:
                    from prguard_ai.db import run_async
                    try:
                        run_async(
                            log_llm_usage(
                                pr_id=pr_id,
                                agent=agent,
                                model=model,
                                prompt_tokens=prompt_tokens,
                                completion_tokens=completion_tokens,
                                estimated_cost_usd=estimated_cost,
                            )
                        )
                    except Exception as e:
                        logger.warning("Failed to log LLM usage to PostgreSQL: %s", e)
                if repo_name:
                    add_usage(repo_name, estimated_cost)
                add_usage(GLOBAL_BUCKET, estimated_cost)
                LLM_TOKENS_USED.labels(agent=agent, model=model).inc(total_tokens)
                semantic_cache.set(f"{agent}:{prompt}", message, meta)
                # Last step: swap the reservation for real usage. Nothing after this
                # can raise, so the caller's release-on-error never double-counts.
                reconcile_tokens(reservation, total_tokens, public=is_public)
                return message, meta
            except CircuitBreakerError:
                raise
            except (openai.RateLimitError, anthropic.RateLimitError) as exc:
                last_error = exc
                span.record_exception(exc)
                logger.warning("Rate limit hit (attempt %s/%s). Backing off.", attempt, MAX_RETRIES)
                time.sleep(RETRY_BACKOFF_SECONDS * attempt)
            except (openai.OpenAIError, anthropic.AnthropicError) as exc:
                last_error = exc
                span.record_exception(exc)
                logger.error("LLM API error: %s", exc)
                if attempt == MAX_RETRIES:
                    raise
                time.sleep(RETRY_BACKOFF_SECONDS * attempt)
            except Exception as exc:
                last_error = exc
                span.record_exception(exc)
                logger.exception("Unexpected error calling LLM API.")
                if attempt == MAX_RETRIES:
                    raise
                time.sleep(RETRY_BACKOFF_SECONDS * attempt)

    assert last_error is not None
    raise last_error


__all__ = [
    "LLMClient",
    "LLMIssueResponse",
    "LLMRefineResponse",
    "LLMCoordinatorResponse",
    "LLMOutputError",
    "LLMOutputValidator",
    "parse_agent_issues",
    "parse_agent_output",
    "generate_analysis",
    "check_llm_health",
    "build_completion_kwargs",
    "is_reasoning_model",
    "is_claude_model",
    "claude_complete",
    "claude_request_kwargs",
    "DEFAULT_MODEL",
    "MAX_TOKENS_PER_REQUEST",
    "MAX_TOKENS_PER_PR",
    "TokenBudgetExceededError",
]


_last_llm_health_check = 0.0
_last_llm_health_status = "unknown"


def check_llm_health() -> str:
    global _last_llm_health_check, _last_llm_health_status
    now = time.time()
    if now - _last_llm_health_check < 30.0:
        return _last_llm_health_status

    offline_mode = settings.prguard_offline_mode
    api_key = settings.active_llm_api_key
    if offline_mode:
        _last_llm_health_status = "offline"
        _last_llm_health_check = now
        return _last_llm_health_status
    if not api_key:
        _last_llm_health_status = "missing_api_key"
        _last_llm_health_check = now
        return _last_llm_health_status

    try:
        client = _get_client()
        if settings.llm_provider == "anthropic":
            # Listing a model is free and proves the key works without spending tokens.
            client.models.retrieve(DEFAULT_MODEL)
            _last_llm_health_status = "connected"
            _last_llm_health_check = now
            return _last_llm_health_status
        client.chat.completions.create(
            model=DEFAULT_MODEL,
            messages=[{"role": "user", "content": "ping"}],
            **build_completion_kwargs(DEFAULT_MODEL, 16),
        )
        _last_llm_health_status = "connected"
    except Exception as exc:
        logger.warning("LLM health check probe failed: %s", exc)
        _last_llm_health_status = f"error: {str(exc)}"

    _last_llm_health_check = now
    return _last_llm_health_status
