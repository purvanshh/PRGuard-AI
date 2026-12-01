"""The daily token cap keeps free data-sharing usage from spilling into billed tokens."""

import fakeredis
import pytest

from prguard_ai.config.settings import settings
from prguard_ai.cost import budget_manager as bm
from prguard_ai.llm.client import calculate_llm_cost


@pytest.fixture
def fake_redis(monkeypatch):
    r = fakeredis.FakeRedis()
    monkeypatch.setattr(bm, "get_redis", lambda: r)
    return r


def test_default_pricing_is_free():
    assert calculate_llm_cost("gpt-5.4-mini", 100_000, 50_000) == 0.0


def test_token_cap_blocks_once_reached(fake_redis, monkeypatch):
    monkeypatch.setattr(settings, "global_daily_token_limit", 1_000)
    assert bm.check_token_budget()
    bm.add_tokens(999)
    assert bm.check_token_budget()
    bm.add_tokens(1)
    assert bm.tokens_used_today() == 1_000
    assert not bm.check_token_budget()


def test_token_cap_zero_disables(fake_redis, monkeypatch):
    monkeypatch.setattr(settings, "global_daily_token_limit", 0)
    bm.add_tokens(10_000_000)
    assert bm.check_token_budget()
