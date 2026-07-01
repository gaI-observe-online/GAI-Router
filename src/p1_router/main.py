"""GAI-OBSERVE P1 Router — FastAPI Application Factory.

The Router is the entry point for all fleet requests. It performs intent
classification, confidence scoring, and persona selection. Every request
flows through P1 before reaching domain specialists.

Architecture:
    - Lifespan context manager for startup/shutdown
    - CORS middleware for cross-origin requests
    - Request-ID propagation for distributed tracing
    - Structured logging with structlog
    - Exception handlers for consistent error responses
    - Prometheus metrics endpoint
"""
from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from p1_router.api.routes import router
from p1_router.core.config import get_settings
from p1_router.core.health import health_router
from p1_router.core.metrics import metrics_router, record_request_latency

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan context manager.

    Handles startup initialization and graceful shutdown.
    """
    settings = get_settings()
    logger.info(
        "p1_router.startup",
        version=settings.app_version,
        environment=settings.environment,
        persona=settings.persona_id,
    )
    yield
    logger.info("p1_router.shutdown", persona=settings.persona_id)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application.

    Returns:
        Configured FastAPI application instance.
    """
    settings = get_settings()

    app = FastAPI(
        title="GAI-OBSERVE P1 Router",
        description="Intent classification and persona selection service for the GAI-OBSERVE fleet.",
        version=settings.app_version,
        docs_url="/docs" if settings.environment != "production" else None,
        redoc_url="/redoc" if settings.environment != "production" else None,
        openapi_url="/openapi.json" if settings.environment != "production" else None,
        lifespan=lifespan,
    )

    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    # Request-ID and timing middleware
    @app.middleware("http")
    async def request_middleware(request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        request.state.request_id = request_id

        start_time = time.perf_counter()
        response = await call_next(request)
        latency = time.perf_counter() - start_time

        response.headers["X-Request-ID"] = request_id
        record_request_latency(request.url.path, request.method, latency)

        logger.info(
            "http.request",
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            latency_ms=round(latency * 1000, 3),
        )
        return response

    # Exception handlers
    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
        logger.warning(
            "exception.value_error",
            request_id=getattr(request.state, "request_id", "unknown"),
            error=str(exc),
        )
        return JSONResponse(
            status_code=400,
            content={
                "error": "Bad Request",
                "detail": str(exc),
                "request_id": getattr(request.state, "request_id", "unknown"),
            },
        )

    @app.exception_handler(Exception)
    async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "unknown")
        logger.error(
            "exception.unhandled",
            request_id=request_id,
            error_type=type(exc).__name__,
            error=str(exc),
        )
        return JSONResponse(
            status_code=500,
            content={
                "error": "Internal Server Error",
                "detail": "An unexpected error occurred. Please try again.",
                "request_id": request_id,
            },
        )

    # Register routers
    app.include_router(health_router, tags=["health"])
    app.include_router(metrics_router, tags=["metrics"])
    app.include_router(router, prefix="/api/v1", tags=["routing"])

    return app


app = create_app()
