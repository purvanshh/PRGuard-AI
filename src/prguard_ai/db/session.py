"""Database engine and session management for PRGuard AI using SQLAlchemy and asyncpg."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Coroutine, TypeVar

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from prguard_ai.config.settings import settings

logger = logging.getLogger(__name__)

T = TypeVar("T")

def normalize_database_url(raw: str) -> str:
    """Map sync driver URLs onto their async equivalents."""
    if raw.startswith("postgres://"):
        raw = raw.replace("postgres://", "postgresql+asyncpg://", 1)
    elif raw.startswith("postgresql://"):
        raw = raw.replace("postgresql://", "postgresql+asyncpg://", 1)
    elif raw.startswith("sqlite:///"):
        raw = raw.replace("sqlite:///", "sqlite+aiosqlite:///", 1)
    return raw


def engine_kwargs(url: str) -> dict[str, Any]:
    if url.startswith("sqlite"):
        # SQLite (single-container deployments such as Hugging Face Spaces).
        # NullPool: reviews run on worker threads with their own event loops, and
        # pooled aiosqlite connections must not be shared across loops.
        from sqlalchemy.pool import NullPool

        return {"connect_args": {"check_same_thread": False}, "poolclass": NullPool, "future": True}
    return {"pool_pre_ping": True, "pool_size": 10, "max_overflow": 20, "future": True}


db_url = normalize_database_url(settings.database_url)

# Initialize asynchronous engine and sessionmaker
engine = create_async_engine(db_url, **engine_kwargs(db_url))

async_session = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    future=True,
)


async def init_db() -> None:
    """Initialize database tables asynchronously."""
    from prguard_ai.db.models import Base
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


def run_async(coro: Coroutine[Any, Any, T]) -> Any:
    """
    Safely execute an asynchronous coroutine from either sync or async environments.
    If there is already a running event loop in the current thread, schedule it as a task
    (fire-and-forget). Otherwise, execute it synchronously using asyncio.run().
    """
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        return loop.create_task(coro)
    else:
        return asyncio.run(coro)
