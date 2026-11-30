import json
import logging
import time
import uuid
from contextlib import asynccontextmanager

import duckdb
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.anomaly.api import router as anomaly_router
from app.core.config import Settings, get_settings
from app.db.storage import connectivity_query, make_metadata_engine, postgres_ready
from app.engines.registry import REGISTRY
from app.quality.api import router as quality_router
from app.warehouse.api import router as warehouse_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=settings.log_level, format="%(message)s")
    logger = logging.getLogger("paradox")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.engine = make_metadata_engine(settings.postgres_url)
        yield
        if app.state.engine is not None:
            app.state.engine.dispose()

    app = FastAPI(title="PARADOX API", version="0.1.0", lifespan=lifespan)
    app.include_router(warehouse_router)
    app.include_router(quality_router)
    app.include_router(anomaly_router)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET"],
        allow_headers=["Content-Type", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_id(request: Request, call_next):
        request.state.request_id = str(uuid.uuid4())
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        logger.info(
            json.dumps(
                {
                    "event": "request",
                    "request_id": request.state.request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - start) * 1000, 2),
                }
            )
        )
        return response

    def error(request: Request, status: int, code: str, message: str, details=None):
        return JSONResponse(
            status_code=status,
            content={
                "code": code,
                "message": message,
                "request_id": request.state.request_id,
                "details": details,
            },
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return error(request, exc.status_code, "http_error", str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return error(request, 422, "validation_error", "Invalid request")

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception):
        logger.exception("Unexpected request failure, request_id=%s", request.state.request_id)
        return error(request, 500, "internal_error", "Internal server error")

    @app.get("/health")
    def health():
        return {"status": "alive"}

    @app.get("/ready")
    def ready():
        try:
            duck = connectivity_query(settings.duckdb_path) == 2
        except duckdb.Error:
            duck = False
        postgres = postgres_ready(app.state.engine)
        ready_status = duck and postgres
        return JSONResponse(
            status_code=200 if ready_status else 503,
            content={
                "status": "ready" if ready_status else "not_ready",
                "dependencies": {
                    "duckdb": "available" if duck else "unavailable",
                    "postgresql": "available"
                    if postgres
                    else ("not_configured" if not settings.postgres_url else "unavailable"),
                },
            },
        )

    @app.get("/api/v1/meta")
    def metadata():
        return {
            "project": "PARADOX",
            "api_version": "v1",
            "phase": "data_quality_intelligence",
            "engines": [
                {"id": item.identity, "version": item.version, "status": item.availability.value}
                for item in REGISTRY
            ],
        }

    return app


app = create_app()
