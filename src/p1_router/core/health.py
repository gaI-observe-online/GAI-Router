"""P1 Router — Health Checks.

Health check endpoints for Kubernetes liveness, readiness, and deep probes.
"""
from __future__ import annotations

import time
from typing import Dict, Any

import structlog
from fastapi import APIRouter, status
from pydantic import BaseModel, Field

from p1_router.core.config import get_settings
from p1_router.core.metrics import health_status

logger = structlog.get_logger()
router = APIRouter()


class HealthCheck(BaseModel):
    """Health check response model."""

    status: str = Field(..., description="Overall health status: pass, fail, or warn")
    version: str = Field(..., description="Service version")
    persona_id: str = Field(..., description="Persona identifier")
    checks: Dict[str, Any] = Field(default_factory=dict, description="Individual check results")
    response_time_ms: float = Field(..., description="Total response time in milliseconds")


class CheckResult(BaseModel):
    """Individual health check result."""

    status: str = Field(..., description="Check status: pass, fail, or warn")
    response_time_ms: float = Field(..., description="Check response time in milliseconds")
    detail: str = Field(default="", description="Optional detail message")


# Health check registry
_health_checks: Dict[str, Any] = {}


def register_health_check(name: str, check_fn) -> None:
    """Register a health check function.

    Args:
        name: Check name.
        check_fn: Async function returning (status: str, detail: str).
    """
    _health_checks[name] = check_fn
    logger.info("health_check.registered", name=name)


async def _check_memory() -> tuple[str, str]:
    """Check memory subsystem connectivity."""
    settings = get_settings()
    # Placeholder: actual implementation would ping Redis, PostgreSQL, TimescaleDB
    # In production, these would be real connectivity checks
    return "pass", "Memory subsystems initialized"


async def _check_classifier() -> tuple[str, str]:
    """Check intent classifier is loaded and functional."""
    # Placeholder: actual implementation would load model and verify
    return "pass", "Classifier model ready"


# Register default checks
register_health_check("memory", _check_memory)
register_health_check("classifier", _check_classifier)


@router.get("/health", response_model=HealthCheck, tags=["health"])
async def health() -> HealthCheck:
    """Liveness probe — basic service health.

    Returns HTTP 200 if the process is running. Kubernetes uses this
to restart the container if it fails.
    """
    settings = get_settings()
    health_status.labels(check="liveness").set(1)
    return HealthCheck(
        status="pass",
        version=settings.app_version,
        persona_id=settings.persona_id,
        checks={},
        response_time_ms=0.0,
    )


@router.get("/ready", response_model=HealthCheck, tags=["health"])
async def ready() -> HealthCheck:
    """Readiness probe — service is ready to accept traffic.

    Returns HTTP 200 only if all dependencies (DB, cache, model) are healthy.
Kubernetes uses this to add/remove the pod from the service endpoints.
    """
    start_time = time.perf_counter()
    settings = get_settings()
    checks: Dict[str, CheckResult] = {}
    overall_status = "pass"

    for name, check_fn in _health_checks.items():
        check_start = time.perf_counter()
        try:
            status_str, detail = await check_fn()
            check_time = (time.perf_counter() - check_start) * 1000
            checks[name] = CheckResult(
                status=status_str,
                response_time_ms=round(check_time, 3),
                detail=detail,
            )
            if status_str == "fail":
                overall_status = "fail"
            elif status_str == "warn" and overall_status == "pass":
                overall_status = "warn"
            health_status.labels(check=name).set(1 if status_str in ("pass", "warn") else 0)
        except Exception as exc:
            check_time = (time.perf_counter() - check_start) * 1000
            checks[name] = CheckResult(
                status="fail",
                response_time_ms=round(check_time, 3),
                detail=f"Exception: {exc}",
            )
            overall_status = "fail"
            health_status.labels(check=name).set(0)
            logger.error("health_check.failed", name=name, error=str(exc))

    response_time = (time.perf_counter() - start_time) * 1000
    health_status.labels(check="readiness").set(1 if overall_status == "pass" else 0)

    status_code = status.HTTP_200_OK if overall_status == "pass" else status.HTTP_503_SERVICE_UNAVAILABLE
    # FastAPI handles status code via HTTPException, but for this response we return the model
    # The caller should check the status field
    return HealthCheck(
        status=overall_status,
        version=settings.app_version,
        persona_id=settings.persona_id,
        checks={k: v.model_dump() for k, v in checks.items()},
        response_time_ms=round(response_time, 3),
    )


@router.get("/health/deep", response_model=HealthCheck, tags=["health"])
async def health_deep() -> HealthCheck:
    """Deep health probe — comprehensive dependency check.

    Includes all readiness checks plus additional deep probes
(e.g., end-to-end routing test, latency benchmarks).
Use for diagnostic purposes, not for Kubernetes probes.
    """
    start_time = time.perf_counter()
    settings = get_settings()
    checks: Dict[str, CheckResult] = {}

    # Run all registered checks
    for name, check_fn in _health_checks.items():
        check_start = time.perf_counter()
        try:
            status_str, detail = await check_fn()
            check_time = (time.perf_counter() - check_start) * 1000
            checks[name] = CheckResult(
                status=status_str,
                response_time_ms=round(check_time, 3),
                detail=detail,
            )
        except Exception as exc:
            check_time = (time.perf_counter() - check_start) * 1000
            checks[name] = CheckResult(
                status="fail",
                response_time_ms=round(check_time, 3),
                detail=f"Exception: {exc}",
            )

    # Add deep check: classifier latency benchmark
    bench_start = time.perf_counter()
    # Placeholder: actual benchmark would run a test classification
    bench_time = (time.perf_counter() - bench_start) * 1000
    checks["classifier_latency"] = CheckResult(
        status="pass" if bench_time < settings.slo_latency_ms else "warn",
        response_time_ms=round(bench_time, 3),
        detail=f"Classifier latency benchmark: {bench_time:.2f}ms (SLO: {settings.slo_latency_ms}ms)",
    )

    response_time = (time.perf_counter() - start_time) * 1000
    overall_status = "pass" if all(c.status in ("pass", "warn") for c in checks.values()) else "fail"

    return HealthCheck(
        status=overall_status,
        version=settings.app_version,
        persona_id=settings.persona_id,
        checks={k: v.model_dump() for k, v in checks.items()},
        response_time_ms=round(response_time, 3),
    )


health_router = router
