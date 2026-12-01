"""Main application entrypoint for PRGuard AI."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

import uvicorn
from fastapi.middleware.cors import CORSMiddleware

from prguard_ai.api.public import router as public_router
from prguard_ai.config.settings import settings
from prguard_ai.db.session import init_db, run_async
from prguard_ai.gh_client.webhook_server import app as webhook_app
from prguard_ai.observability.structured_logging import configure_structured_logging
from prguard_ai.observability.tracing import configure_tracing

logger = logging.getLogger(__name__)

app = webhook_app
app.title = "PRGuard AI"
app.description = "Multi-agent pull request reviewer: GitHub webhook + public review API."

class BodySizeLimitMiddleware:
    """Reject request bodies over ``max_bytes`` before they are buffered or parsed.

    Checks the declared Content-Length up front and counts streamed bytes for
    chunked uploads, so an oversized body never reaches JSON decoding.
    """

    def __init__(self, app, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        for name, value in scope.get("headers") or []:
            if name == b"content-length":
                try:
                    if int(value) > self.max_bytes:
                        return await self._reject(send)
                except ValueError:
                    return await self._reject(send, status=400)
        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise _BodyTooLarge()
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _BodyTooLarge:
            await self._reject(send)

    @staticmethod
    async def _reject(send, status: int = 413) -> None:
        body = b'{"detail":{"code":"body_too_large","message":"Request body is too large."}}'
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json"),
                                (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})


class _BodyTooLarge(Exception):
    pass


# Room for the largest accepted diff after JSON escaping, plus the envelope.
app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.public_max_diff_bytes * 2 + 16_384)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.cors_origin_regex or None,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
    max_age=600,
)
app.include_router(public_router)


@app.get("/", include_in_schema=False)
async def root() -> dict:
    return {
        "name": "PRGuard AI",
        "status": "ok",
        "docs": "/docs",
        "endpoints": ["/api/status", "/api/reviews", "/webhook", "/health"],
    }


async def _on_startup() -> None:
    try:
        await init_db()
    except Exception:  # keep serving the stateless public API if the DB is unavailable
        logger.exception("Database initialisation failed; continuing without audit storage.")


# Lifespan hook instead of add_event_handler, which newer FastAPI versions removed.
_previous_lifespan = app.router.lifespan_context


@asynccontextmanager
async def _lifespan(application):
    await _on_startup()
    async with _previous_lifespan(application) as state:
        yield state


app.router.lifespan_context = _lifespan


def _configure_logging() -> None:
    configure_structured_logging()


def startup() -> None:
    _configure_logging()
    configure_tracing(service_name="prguard-api")
    run_async(init_db())


def run() -> None:
    _configure_logging()
    configure_tracing(service_name="prguard-api")
    uvicorn.run(
        "prguard_ai.main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8000")),
        reload=False,
    )


if __name__ == "__main__":
    run()
