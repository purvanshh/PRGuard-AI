"""Per-repository LLM cost budgeting for PRGuard AI."""

from __future__ import annotations

import datetime as dt
from typing import Final

from prguard_ai.config.settings import settings
from prguard_ai.task_queue.redis_client import RedisClientError, get_redis

_DAILY_LIMIT_USD = settings.daily_limit_usd


def _bucket_key(repo_name: str, day: dt.date) -> str:
    return f"prguard:budget:{repo_name}:{day.isoformat()}"


def add_usage(repo_name: str, cost_usd: float) -> None:
    """Increment the daily cost bucket for a repository."""
    if cost_usd <= 0:
        return
    today = dt.date.today()
    key = _bucket_key(repo_name, today)
    try:
        r = get_redis()
        r.incrbyfloat(key, float(cost_usd))
        # Ensure the bucket expires at the end of the day.
        expiry = dt.datetime.combine(today, dt.time.max)
        r.expireat(key, int(expiry.timestamp()))
    except (RedisClientError, Exception):
        # If Redis is unavailable, skip cost tracking rather than failing the request.
        return


GLOBAL_BUCKET: Final[str] = "__global__"
TOKEN_BUCKET: Final[str] = "__tokens__"


def add_tokens(count: int) -> None:
    """Add to today's global token counter (tracked whatever the price is)."""
    if count <= 0:
        return
    today = dt.date.today()
    key = _bucket_key(TOKEN_BUCKET, today)
    try:
        r = get_redis()
        r.incrby(key, int(count))
        r.expireat(key, int(dt.datetime.combine(today, dt.time.max).timestamp()))
    except (RedisClientError, Exception):
        return


PUBLIC_TOKEN_BUCKET: Final[str] = "__public_tokens__"
PUBLIC_COST_BUCKET: Final[str] = "__public__"


def tokens_used_today(bucket: str = TOKEN_BUCKET) -> int:
    try:
        raw = get_redis().get(_bucket_key(bucket, dt.date.today()))
        return int(raw or 0)
    except (RedisClientError, Exception, ValueError):
        return 0


def _reserve(bucket: str, count: int, limit: int) -> bool:
    """Atomically add ``count`` to today's ``bucket`` unless that would exceed ``limit``.

    INCRBY is atomic, so concurrent callers can never both slip under the cap:
    whoever pushes the counter past the limit rolls back their own reservation.
    """
    if count <= 0 or limit <= 0:
        return True
    today = dt.date.today()
    key = _bucket_key(bucket, today)
    try:
        r = get_redis()
        new_total = int(r.incrby(key, int(count)))
        r.expireat(key, int(dt.datetime.combine(today, dt.time.max).timestamp()))
        if new_total > limit:
            r.decrby(key, int(count))
            return False
        return True
    except (RedisClientError, Exception):
        # Metering outage: fail open like the rest of the budget layer.
        return True


def _adjust(bucket: str, delta: int) -> None:
    if not delta:
        return
    try:
        get_redis().incrby(_bucket_key(bucket, dt.date.today()), int(delta))
    except (RedisClientError, Exception):
        return


def reserve_tokens(count: int, public: bool = False) -> bool:
    """Reserve ``count`` tokens against today's global cap (and the public share).

    Returns False, reserving nothing, when the call would cross a cap.
    """
    limit = settings.global_daily_token_limit
    if limit <= 0:
        return True
    if public:
        public_limit = int(limit * max(0.0, min(1.0, settings.public_token_share)))
        if not _reserve(PUBLIC_TOKEN_BUCKET, count, public_limit):
            return False
    if not _reserve(TOKEN_BUCKET, count, limit):
        if public:
            _adjust(PUBLIC_TOKEN_BUCKET, -count)
        return False
    return True


def reconcile_tokens(reserved: int, actual: int, public: bool = False) -> None:
    """Replace a reservation with the provider-reported usage (or release it with actual=0)."""
    delta = int(actual) - int(reserved)
    if settings.global_daily_token_limit <= 0:
        add_tokens(max(0, int(actual)))
        return
    _adjust(TOKEN_BUCKET, delta)
    if public:
        _adjust(PUBLIC_TOKEN_BUCKET, delta)


def reserve_client_tokens(client_id: str, count: int) -> bool:
    """Per-client daily token quota for the anonymous public API."""
    return _reserve(f"__client__:{client_id}", count, settings.public_daily_tokens_per_ip)


def check_token_budget() -> bool:
    """Return True while today's token use is under GLOBAL_DAILY_TOKEN_LIMIT (0 = no cap)."""
    limit = settings.global_daily_token_limit
    return limit <= 0 or tokens_used_today() < limit


def check_global_budget() -> bool:
    """Return True while total spend today is under GLOBAL_DAILY_LIMIT_USD."""
    return _within(GLOBAL_BUCKET, settings.global_daily_limit_usd)


def check_budget(repo_name: str) -> bool:
    """Return True if the repository is still within its daily cost budget.

    If Redis is unavailable, we treat the budget as not exceeded to avoid
    hard-failing reviews due to metering issues.
    """
    return _within(repo_name, _DAILY_LIMIT_USD)


def _within(bucket: str, limit: float) -> bool:
    today = dt.date.today()
    key = _bucket_key(bucket, today)
    try:
        r = get_redis()
        raw = r.get(key)
    except (RedisClientError, Exception):
        return True
    if raw is None:
        return True
    try:
        current = float(raw)
    except (TypeError, ValueError):
        current = 0.0
    return current <= limit


__all__ = [
    "add_usage", "check_budget", "check_global_budget", "add_tokens", "check_token_budget",
    "tokens_used_today", "GLOBAL_BUCKET", "TOKEN_BUCKET", "_DAILY_LIMIT_USD",
    "reserve_tokens", "reconcile_tokens", "reserve_client_tokens",
    "PUBLIC_TOKEN_BUCKET", "PUBLIC_COST_BUCKET",
]

