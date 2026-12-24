"""Application factory for uvicorn backend.app.main:create_app --factory."""

import json
import logging
from contextlib import asynccontextmanager
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from backend.app.api import analytics, auth, chat, conversations, feedback, library, search, studio
from backend.app.core.config import Settings
from backend.app.core.limits import RequestLimits
from backend.app.services.document_processing.validation import MAX_BYTES
from ml.inference.adapters import AdapterManager

_HTTP_LOG = logging.getLogger("esg.http")


def _route_label(request: Request) -> str:
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    return path if isinstance(path, str) else "<unmatched>"


def _is_db_timeout(exc: SQLAlchemyError) -> bool:
    if isinstance(exc, PoolTimeoutError):
        return True
    if isinstance(exc, OperationalError):
        orig = getattr(exc, "orig", None)
        if getattr(orig, "sqlstate", None) == "57014":
            return True
        if "statement timeout" in str(exc).lower():
            return True
    return False


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app):
        app.state.engine = settings.connect()
        try:
            yield
        finally:
            app.state.engine.dispose()

    app = FastAPI(title="ESG Knowledge Copilot", lifespan=lifespan)
    app.state.settings = settings
    app.state.limits = RequestLimits()
    app.state.adapter_manager = AdapterManager(max_adapters=settings.max_loaded_adapters)
    app.state.generate = search.LocalGenerator(manager=app.state.adapter_manager)

    @app.middleware("http")
    async def boundary(request: Request, call_next):
        started = perf_counter()
        request.state.request_id = uuid4()
        if request.url.path.endswith("/evaluations/files"):
            limit = 256 * 1024 + 16384
        elif request.url.path.endswith("/files"):
            limit = MAX_BYTES + 16384
        elif request.url.path.endswith("/grades"):
            limit = 128 * 1024
        else:
            limit = 8192
        size = request.headers.get("content-length", "")
        if request.method == "POST" and (
            "transfer-encoding" in request.headers or not size.isdecimal()
        ):
            response = JSONResponse({"detail": "Content-Length required"}, 411)
        elif size and (not size.isdecimal() or len(size) > 10 or int(size) > limit):
            response = JSONResponse({"detail": "Request too large"}, 413)
        else:
            response = await call_next(request)
        response.headers["X-Request-ID"] = str(request.state.request_id)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        _HTTP_LOG.info(
            json.dumps(
                {
                    "event": "http_request",
                    "request_id": str(request.state.request_id),
                    "method": request.method,
                    "route": _route_label(request),
                    "status": response.status_code,
                    "duration_ms": round((perf_counter() - started) * 1000, 2),
                },
                separators=(",", ":"),
            )
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"detail": "Invalid request"}, 422)

    @app.exception_handler(SQLAlchemyError)
    async def unavailable(request, exc):
        if _is_db_timeout(exc):
            return JSONResponse({"detail": "Database timeout"}, 504)
        return JSONResponse({"detail": "Database unavailable"}, 503)

    @app.get("/health/live")
    def live():
        return {"status": "ok"}

    @app.get("/health/ready")
    def ready(db: auth.DB):
        # Verify least-privilege esg_api connectivity and core schema tables without
        # requesting owner-only privileges on alembic_version.
        db.execute(text("SELECT id FROM passages LIMIT 0"))
        db.execute(text("SELECT id FROM source_files LIMIT 0"))
        db.execute(text("SELECT tenant_id FROM chat_usage_events LIMIT 0"))
        return {"status": "ready", "database": "ok"}

    app.include_router(auth.router)
    app.include_router(library.router)
    app.include_router(search.router)
    app.include_router(chat.router)
    app.include_router(conversations.router)
    app.include_router(feedback.router)
    app.include_router(analytics.router)
    app.include_router(studio.router)
    app.include_router(studio.releases_router)
    return app
