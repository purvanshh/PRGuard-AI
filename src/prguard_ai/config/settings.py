"""Application settings for PRGuard AI."""

from __future__ import annotations

import logging
import os
from pydantic_settings import BaseSettings
from pydantic import Field, model_validator


LLM_PROVIDERS = frozenset({"openai", "deepseek", "anthropic"})


class Settings(BaseSettings):
    """Environment-driven configuration settings."""

    deepseek_api_key: str = Field("", validation_alias="DEEPSEEK_API_KEY")
    llm_provider: str = Field("openai", validation_alias="LLM_PROVIDER")
    # Optional override; empty means the provider's default endpoint.
    llm_base_url: str = Field("", validation_alias="LLM_BASE_URL")
    llm_model: str = Field("gpt-5.4-mini", validation_alias="LLM_MODEL")
    # Reasoning effort. GPT-5 / o-series: none | low | medium | high.
    # Claude (LLM_PROVIDER=anthropic): low | medium | high | xhigh | max ("none" maps to low).
    llm_reasoning_effort: str = Field("low", validation_alias="LLM_REASONING_EFFORT")
    # Extra completion tokens granted to reasoning models so hidden reasoning
    # does not starve the visible answer. Not counted against PR budgets.
    llm_reasoning_headroom: int = Field(1024, validation_alias="LLM_REASONING_HEADROOM")
    # USD per 1M tokens for cost tracking. 0 by default: with OpenAI's data-sharing
    # programme, gpt-5.4-mini usage inside the daily free allowance is not billed.
    llm_input_price_per_m: float = Field(0.0, validation_alias="LLM_INPUT_PRICE_PER_M")
    llm_output_price_per_m: float = Field(0.0, validation_alias="LLM_OUTPUT_PRICE_PER_M")
    openai_api_key: str = Field("", validation_alias="OPENAI_API_KEY")
    anthropic_api_key: str = Field("", validation_alias="ANTHROPIC_API_KEY")
    github_token: str = Field("", validation_alias="GITHUB_TOKEN")
    github_webhook_secret: str = Field("", validation_alias="GITHUB_WEBHOOK_SECRET")
    redis_url: str = Field("redis://redis:6379/0", validation_alias="REDIS_URL")
    chroma_persist_dir: str = Field(".chroma", validation_alias="CHROMA_PERSIST_DIR")
    prguard_offline_mode: bool = Field(False, validation_alias="PRGUARD_OFFLINE_MODE")
    llm_circuit_fail_max: int = Field(5, validation_alias="LLM_CIRCUIT_FAIL_MAX")
    llm_circuit_reset_timeout: int = Field(60, validation_alias="LLM_CIRCUIT_RESET_TIMEOUT")
    database_url: str = Field("postgresql+asyncpg://postgres:postgres@localhost:5432/prguard", validation_alias="DATABASE_URL")

    # Audited environment configurations
    github_app_private_key: str = Field("", validation_alias="GITHUB_APP_PRIVATE_KEY")
    github_app_id: str = Field("", validation_alias="GITHUB_APP_ID")
    github_app_installation_id: str = Field("", validation_alias="GITHUB_APP_INSTALLATION_ID")
    prguard_fake_diff_path: str = Field("", validation_alias="PRGUARD_FAKE_DIFF_PATH")
    otel_exporter_otlp_endpoint: str = Field("http://localhost:4317", validation_alias="OTEL_EXPORTER_OTLP_ENDPOINT")
    redis_mode: str = Field("single", validation_alias="REDIS_MODE")
    celery_eager: bool = Field(False, validation_alias="CELERY_EAGER")
    redis_socket_timeout: float = Field(2.0, validation_alias="REDIS_SOCKET_TIMEOUT")
    redis_connect_retries: int = Field(3, validation_alias="REDIS_CONNECT_RETRIES")
    redis_sentinel_hosts: str = Field("", validation_alias="REDIS_SENTINEL_HOSTS")
    redis_sentinel_service_name: str = Field("mymaster", validation_alias="REDIS_SENTINEL_SERVICE_NAME")
    redis_fallback_to_memory: bool = Field(False, validation_alias="REDIS_FALLBACK_TO_MEMORY")

    # Hardcoded constants centralized
    max_files_per_pr: int = Field(50, validation_alias="MAX_FILES_PER_PR")
    global_concurrency_limit: int = Field(5, validation_alias="GLOBAL_CONCURRENCY_LIMIT")
    repo_cache_dir: str = Field(".repo_cache", validation_alias="REPO_CACHE_DIR")
    repo_cache_max_size_gb: float = Field(10.0, validation_alias="REPO_CACHE_MAX_SIZE_GB")
    processing_ttl_seconds: int = Field(900, validation_alias="PROCESSING_TTL_SECONDS")
    daily_limit_usd: float = Field(5.0, validation_alias="DAILY_LIMIT_USD")
    # Hard cap on total LLM spend per day across all repositories and users.
    global_daily_limit_usd: float = Field(10.0, validation_alias="GLOBAL_DAILY_LIMIT_USD")
    # Hard cap on total LLM tokens per day. Keep it under your account's free
    # data-sharing allowance so usage never spills into billed tokens. 0 disables it.
    global_daily_token_limit: int = Field(2_000_000, validation_alias="GLOBAL_DAILY_TOKEN_LIMIT")
    max_tokens_per_request: int = Field(2048, validation_alias="MAX_TOKENS_PER_REQUEST")
    # Per-review token allowance, counting prompt AND completion tokens.
    max_tokens_per_pr: int = Field(400_000, validation_alias="MAX_TOKENS_PER_PR")
    # Required for /config, with no default: when unset the admin endpoint is disabled (503).
    admin_token: str = Field("", validation_alias="ADMIN_TOKEN")

    # Semgrep static analysis integration
    semgrep_binary: str = Field("semgrep", validation_alias="SEMGREP_BINARY")
    semgrep_configs: str = Field("p/owasp-top-ten", validation_alias="SEMGREP_CONFIGS")
    semgrep_timeout_seconds: int = Field(90, validation_alias="SEMGREP_TIMEOUT_SECONDS")
    semgrep_max_target_bytes: int = Field(2_000_000, validation_alias="SEMGREP_MAX_TARGET_BYTES")
    semgrep_baseline_ref: str = Field("origin/main", validation_alias="SEMGREP_BASELINE_REF")
    semgrep_persist_logs: bool = Field(True, validation_alias="SEMGREP_PERSIST_LOGS")

    # Public review API (used by the web frontend)
    public_api_enabled: bool = Field(True, validation_alias="PUBLIC_API_ENABLED")
    cors_origins: str = Field(
        "http://localhost:3000,http://127.0.0.1:3000", validation_alias="CORS_ORIGINS"
    )
    cors_origin_regex: str = Field(
        r"https://.*\.vercel\.app|http://(localhost|127\.0\.0\.1)(:\d+)?", validation_alias="CORS_ORIGIN_REGEX"
    )
    public_reviews_per_hour: int = Field(1, validation_alias="PUBLIC_REVIEWS_PER_HOUR")
    public_max_diff_bytes: int = Field(300_000, validation_alias="PUBLIC_MAX_DIFF_BYTES")
    public_max_concurrent_reviews: int = Field(3, validation_alias="PUBLIC_MAX_CONCURRENT_REVIEWS")
    # X-Forwarded-For is honoured only when the TCP peer is one of these proxies
    # (comma-separated IPs/CIDRs). Empty means "never trust forwarded headers".
    trust_proxy_headers: bool = Field(False, validation_alias="TRUST_PROXY_HEADERS")
    trusted_proxies: str = Field("", validation_alias="TRUSTED_PROXIES")
    # Optional token used ONLY for public-API GitHub fetches. Never the webhook /
    # repository credential: anonymous callers must not borrow its access.
    public_github_token: str = Field("", validation_alias="PUBLIC_GITHUB_TOKEN")
    # Estimated LLM tokens one client IP may spend per day through the public API.
    public_daily_tokens_per_ip: int = Field(600_000, validation_alias="PUBLIC_DAILY_TOKENS_PER_IP")
    # Share of GLOBAL_DAILY_TOKEN_LIMIT that public traffic may use; the rest is
    # reserved for webhook-installed repositories.
    public_token_share: float = Field(0.8, validation_alias="PUBLIC_TOKEN_SHARE")
    # Running a repository's tests executes its code; only enable with the worker
    # isolated in its own container (no secrets, no network).
    allow_repo_test_execution: bool = Field(False, validation_alias="PRGUARD_ALLOW_TEST_EXECUTION")
    # Upper bound on rule-based issues fed into arbitration per review.
    max_issues_for_arbitration: int = Field(500, validation_alias="MAX_ISSUES_FOR_ARBITRATION")

    model_config = {"extra": "ignore", "env_file": ".env"}

    @property
    def active_llm_api_key(self) -> str:
        """API key for the configured LLM provider."""
        if self.llm_provider == "anthropic":
            return self.anthropic_api_key
        return self.deepseek_api_key if self.llm_provider == "deepseek" else self.openai_api_key

    @property
    def active_llm_key_name(self) -> str:
        """Environment variable that holds the configured provider's key."""
        return {
            "anthropic": "ANTHROPIC_API_KEY",
            "deepseek": "DEEPSEEK_API_KEY",
        }.get(self.llm_provider, "OPENAI_API_KEY")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @model_validator(mode="after")
    def validate_keys(self) -> Settings:
        if self.llm_provider not in LLM_PROVIDERS:
            raise ValueError(f"Unknown LLM_PROVIDER: {self.llm_provider}")
        is_testing = os.getenv("PRGUARD_TESTING") == "true" or "PYTEST_CURRENT_TEST" in os.environ
        if not is_testing and not self.prguard_offline_mode:
            if not self.active_llm_api_key:
                # Don't crash the server: without a key the agents still run their
                # rule-based/AST checks and /api/status reports llm_configured=false.
                key_name = self.active_llm_key_name
                logging.getLogger(__name__).warning(
                    "%s is not set; LLM analysis is disabled until it is configured.", key_name
                )
            # GITHUB_TOKEN and GITHUB_WEBHOOK_SECRET are optional: without a token,
            # public PRs are fetched anonymously (lower rate limits); without a
            # webhook secret the /webhook endpoint refuses all deliveries.
        return self


settings = Settings()

__all__ = ["settings", "Settings", "LLM_PROVIDERS"]


