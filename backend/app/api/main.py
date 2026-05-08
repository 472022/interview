"""FastAPI ASGI entrypoint."""
from __future__ import annotations

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

try:  # OTel is optional infra-dep
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
except ImportError:
    FastAPIInstrumentor = None  # type: ignore[assignment]

from app.api.routers import (
    artifacts,
    interviews,
    jobs,
    livekit,
    profile,
    resume,
)
from app.core.cache import close_redis, get_redis
from app.core.config import get_settings
from app.core.db import create_all, dispose_engine
from app.core.logging import configure_logging, get_logger
from app.core.telemetry import init_tracing
from app.workers.queue import close_pool

log = get_logger(__name__)
limiter = Limiter(key_func=get_remote_address, default_limits=["240/minute"])


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    init_tracing()
    settings = get_settings()

    if settings.auto_create_tables:
        try:
            await create_all()
            log.info("db.tables_ready")
        except Exception as exc:  # noqa: BLE001
            log.error("db.create_all_failed", error=str(exc))

    if settings.redis_enabled:
        r = get_redis()
        if r is not None:
            try:
                await r.ping()
            except Exception as exc:  # noqa: BLE001
                log.warning("redis.unavailable", error=str(exc))

    log.info("api.started", env=settings.env, sqlite=settings.is_sqlite,
             redis=settings.redis_enabled)
    try:
        yield
    finally:
        await close_redis()
        await close_pool()
        await dispose_engine()
        log.info("api.stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Interview Backend",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if not settings.is_production else None,
        redoc_url=None,
    )

    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(interviews.router, prefix="/api/interviews", tags=["interviews"])
    app.include_router(artifacts.router, prefix="/api/interviews", tags=["artifacts"])
    app.include_router(livekit.router, prefix="/api/livekit", tags=["livekit"])
    app.include_router(profile.router, prefix="/api/profile", tags=["profile"])
    app.include_router(jobs.router, prefix="/api/jobs", tags=["jobs"])
    app.include_router(resume.router, prefix="/api/resume-analyse", tags=["resume"])

    @app.get("/healthz", tags=["health"])
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:  # noqa: ARG001
        log.exception("unhandled", error=str(exc))
        return JSONResponse(status_code=500, content={"error": "internal_error"})

    if settings.prometheus_enabled:
        Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)

    if FastAPIInstrumentor is not None:
        FastAPIInstrumentor.instrument_app(app)
    return app


app = create_app()
