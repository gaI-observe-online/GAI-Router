"""P1 Router — Core Metrics.

Prometheus metrics for observability.
"""
from __future__ import annotations

from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from fastapi import APIRouter, Response

router = APIRouter()

# Request latency by endpoint and method
request_latency = Histogram(
    "p1_router_request_latency_seconds",
    "Request latency in seconds",
    ["path", "method"],
    buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0],
)

# Total requests by endpoint, method, and status
request_count = Counter(
    "p1_router_requests_total",
    "Total requests",
    ["path", "method", "status_code"],
)

# Routing latency specifically
routing_latency = Histogram(
    "p1_router_routing_latency_seconds",
    "Intent classification and routing latency",
    ["classifier", "result"],
    buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0],
)

# Routing decisions by target persona
routing_decisions = Counter(
    "p1_router_routing_decisions_total",
    "Routing decisions by target persona",
    ["target_persona", "confidence_bucket"],
)

# Confidence score distribution
confidence_scores = Histogram(
    "p1_router_confidence_scores",
    "Routing confidence score distribution",
    ["classifier"],
    buckets=[0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0],
)

# Fallback activations (when confidence < threshold)
fallback_activations = Counter(
    "p1_router_fallback_activations_total",
    "Fallback routing activations",
    ["reason"],
)

# Active connections
active_connections = Gauge(
    "p1_router_active_connections",
    "Number of active connections",
)

# Health check status
health_status = Gauge(
    "p1_router_health_status",
    "Health check status (1 = healthy, 0 = unhealthy)",
    ["check"],
)


def record_request_latency(path: str, method: str, latency: float) -> None:
    """Record request latency metric.

    Args:
        path: Request path.
        method: HTTP method.
        latency: Latency in seconds.
    """
    request_latency.labels(path=path, method=method).observe(latency)


def record_routing_latency(classifier: str, result: str, latency: float) -> None:
    """Record routing latency metric.

    Args:
        classifier: Classifier model used.
        result: Routing result (success, fallback, error).
        latency: Latency in seconds.
    """
    routing_latency.labels(classifier=classifier, result=result).observe(latency)


def record_routing_decision(target_persona: str, confidence: float) -> None:
    """Record routing decision metric.

    Args:
        target_persona: Selected target persona ID.
        confidence: Confidence score (0.0-1.0).
    """
    # Bucket confidence into ranges for aggregation
    if confidence >= 0.95:
        bucket = "0.95-1.0"
    elif confidence >= 0.9:
        bucket = "0.9-0.95"
    elif confidence >= 0.8:
        bucket = "0.8-0.9"
    elif confidence >= 0.7:
        bucket = "0.7-0.8"
    elif confidence >= 0.6:
        bucket = "0.6-0.7"
    elif confidence >= 0.5:
        bucket = "0.5-0.6"
    else:
        bucket = "0.0-0.5"
    routing_decisions.labels(target_persona=target_persona, confidence_bucket=bucket).inc()


def record_confidence_score(classifier: str, score: float) -> None:
    """Record confidence score distribution.

    Args:
        classifier: Classifier model used.
        score: Confidence score (0.0-1.0).
    """
    confidence_scores.labels(classifier=classifier).observe(score)


def record_fallback(reason: str) -> None:
    """Record fallback activation.

    Args:
        reason: Why fallback was activated (low_confidence, ambiguous, error).
    """
    fallback_activations.labels(reason=reason).inc()


metrics_router = APIRouter()


@metrics_router.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    """Prometheus metrics endpoint."""
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )
