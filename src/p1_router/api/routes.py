"""P1 Router — API Routes.

Main routing endpoints for intent classification and persona selection.
"""
from __future__ import annotations

import time
from typing import List, Optional

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse

from p1_router.api.schemas import (
    RouteRequest,
    RouteResponse,
    BatchRouteRequest,
    BatchRouteResponse,
    HealthResponse,
)
from p1_router.core.auth import User, require_scope
from p1_router.core.config import get_settings
from p1_router.core.metrics import (
    record_routing_latency,
    record_routing_decision,
    record_confidence_score,
    record_fallback,
)
from p1_router.domain.router_logic import IntentClassifier
from p1_router.domain.router_models import ClassificationResult

logger = structlog.get_logger()
router = APIRouter()

# Initialize classifier (singleton)
_classifier: Optional[IntentClassifier] = None


async def _get_classifier() -> IntentClassifier:
    """Get or initialize the intent classifier."""
    global _classifier
    if _classifier is None:
        settings = get_settings()
        _classifier = IntentClassifier(model=settings.classifier_model)
        await _classifier.load()
        logger.info("classifier.loaded", model=settings.classifier_model)
    return _classifier


@router.post("/route", response_model=RouteResponse, status_code=status.HTTP_200_OK)
async def route_request(
    request: RouteRequest,
    user: User = Depends(require_scope("route")),
) -> RouteResponse:
    """Classify intent and route to optimal persona.

    - **user_request**: The user's natural language request
    - **context**: Optional context (conversation history, user preferences)
    - **required_persona**: Optional forced persona override

    Returns the selected persona with confidence score and routing rationale.
    """
    start_time = time.perf_counter()
    settings = get_settings()
    classifier = await _get_classifier()

    try:
        # Perform intent classification
        result: ClassificationResult = await classifier.classify(
            request=request.user_request,
            context=request.context or {},
            required_persona=request.required_persona,
        )

        latency = time.perf_counter() - start_time
        record_routing_latency(
            classifier=settings.classifier_model,
            result="success" if result.confidence >= settings.confidence_threshold else "fallback",
            latency=latency,
        )
        record_confidence_score(
            classifier=settings.classifier_model,
            score=result.confidence,
        )
        record_routing_decision(
            target_persona=result.target_persona,
            confidence=result.confidence,
        )

        if result.confidence < settings.confidence_threshold:
            record_fallback(reason="low_confidence")
            logger.warning(
                "routing.fallback",
                request_id=request.request_id,
                confidence=result.confidence,
                threshold=settings.confidence_threshold,
                fallback_persona=settings.fallback_persona,
            )

        logger.info(
            "routing.success",
            request_id=request.request_id,
            target_persona=result.target_persona,
            confidence=round(result.confidence, 4),
            latency_ms=round(latency * 1000, 3),
            user_id=user.user_id,
        )

        return RouteResponse(
            request_id=request.request_id,
            target_persona=result.target_persona,
            confidence=round(result.confidence, 4),
            fallback_used=result.confidence < settings.confidence_threshold,
            fallback_reason=result.fallback_reason if result.confidence < settings.confidence_threshold else None,
            rationale=result.rationale,
            suggested_personas=result.suggested_personas,
            estimated_latency_ms=result.estimated_latency_ms,
            metadata={
                "classifier": settings.classifier_model,
                "user_id": user.user_id,
                "routing_time_ms": round(latency * 1000, 3),
            },
        )

    except Exception as exc:
        latency = time.perf_counter() - start_time
        record_routing_latency(
            classifier=settings.classifier_model,
            result="error",
            latency=latency,
        )
        logger.error(
            "routing.error",
            request_id=request.request_id,
            error=str(exc),
            latency_ms=round(latency * 1000, 3),
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Routing failed: {exc}",
        )


@router.post("/route/batch", response_model=BatchRouteResponse)
async def route_batch(
    request: BatchRouteRequest,
    user: User = Depends(require_scope("route")),
) -> BatchRouteResponse:
    """Batch route multiple requests.

    Efficiently classifies and routes multiple requests in a single call.
    Useful for bulk processing and analytics pipelines.
    """
    start_time = time.perf_counter()
    classifier = await _get_classifier()
    results: List[RouteResponse] = []
    errors: List[dict] = []

    for req in request.requests:
        try:
            result = await classifier.classify(
                request=req.user_request,
                context=req.context or {},
                required_persona=req.required_persona,
            )
            settings = get_settings()

            results.append(
                RouteResponse(
                    request_id=req.request_id,
                    target_persona=result.target_persona,
                    confidence=round(result.confidence, 4),
                    fallback_used=result.confidence < settings.confidence_threshold,
                    fallback_reason=result.fallback_reason if result.confidence < settings.confidence_threshold else None,
                    rationale=result.rationale,
                    suggested_personas=result.suggested_personas,
                    estimated_latency_ms=result.estimated_latency_ms,
                    metadata={"batch": True},
                )
            )
        except Exception as exc:
            errors.append({
                "request_id": req.request_id,
                "error": str(exc),
            })

    latency = time.perf_counter() - start_time
    logger.info(
        "routing.batch",
        count=len(request.requests),
        success=len(results),
        errors=len(errors),
        latency_ms=round(latency * 1000, 3),
        user_id=user.user_id,
    )

    return BatchRouteResponse(
        batch_id=request.batch_id,
        results=results,
        errors=errors,
        total_count=len(request.requests),
        success_count=len(results),
        error_count=len(errors),
        processing_time_ms=round(latency * 1000, 3),
    )


@router.get("/personas", response_model=List[dict])
async def list_personas(
    user: User = Depends(require_scope("read")),
) -> List[dict]:
    """List all available personas with their capabilities.

    Returns a catalog of personas that P1 can route to,
    with their primary skills and SLOs.
    """
    # Persona catalog from fleet registry
    personas = [
        {
            "id": "p1",
            "name": "Router",
            "tier": "platform",
            "skills": ["intent_classification", "persona_selection", "confidence_scoring"],
            "slo_latency_ms": 100,
            "slo_availability": 99.99,
        },
        {
            "id": "p2",
            "name": "Ledger Keeper",
            "tier": "platform",
            "skills": ["audit_trails", "hash_chains", "evidence_immutability"],
            "slo_latency_ms": 100,
            "slo_availability": 99.99,
        },
        {
            "id": "p3",
            "name": "Hallucination Guard",
            "tier": "platform",
            "skills": ["claim_verification", "evidence_binding", "trust_scoring"],
            "slo_latency_ms": 200,
            "slo_availability": 99.99,
        },
        {
            "id": "g1",
            "name": "Arbiter",
            "tier": "governance",
            "skills": ["compliance_certification", "binding_decisions", "veto_power"],
            "slo_latency_ms": 500,
            "slo_availability": 99.99,
        },
        {
            "id": "d2",
            "name": "Security Architect",
            "tier": "domain",
            "skills": ["defensive_security", "sbom", "zero_trust", "compliance"],
            "slo_latency_ms": 2000,
            "slo_availability": 99.9,
        },
        {
            "id": "d9",
            "name": "Forward Engineer",
            "tier": "domain",
            "skills": ["code_generation", "tdd", "api_design", "security_hardening"],
            "slo_latency_ms": 5000,
            "slo_availability": 99.9,
        },
    ]
    return personas


@router.get("/stats", response_model=dict)
async def get_stats(
    user: User = Depends(require_scope("read")),
) -> dict:
    """Get routing statistics.

    Returns aggregate metrics about routing performance,
    including top routed personas and confidence distribution.
    """
    # Placeholder: in production, this would query Prometheus/DB
    return {
        "total_routes": 0,
        "avg_confidence": 0.0,
        "fallback_rate": 0.0,
        "top_personas": [],
        "classifier_performance": {},
    }
