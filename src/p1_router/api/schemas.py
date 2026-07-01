"""P1 Router — API Schemas.

Pydantic v2 models for API request/response validation.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class RouteRequest(BaseModel):
    """Single routing request."""

    request_id: str = Field(..., description="Unique request identifier (UUID)")
    user_request: str = Field(..., min_length=1, max_length=10000, description="User's natural language request")
    context: Optional[Dict[str, Any]] = Field(default=None, description="Conversation context, user preferences, history")
    required_persona: Optional[str] = Field(default=None, description="Force routing to a specific persona ID")
    user_id: Optional[str] = Field(default=None, description="User identifier for personalization")
    priority: str = Field(default="normal", description="Request priority: low, normal, high, critical")

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: str) -> str:
        """Validate priority level."""
        allowed = {"low", "normal", "high", "critical"}
        if v.lower() not in allowed:
            raise ValueError(f"priority must be one of {allowed}")
        return v.lower()


class RouteResponse(BaseModel):
    """Single routing response."""

    request_id: str = Field(..., description="Echo of the request ID")
    target_persona: str = Field(..., description="Selected persona ID (e.g., 'd2', 'g1', 'p3')")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Routing confidence score (0.0-1.0)")
    fallback_used: bool = Field(default=False, description="Whether fallback routing was activated")
    fallback_reason: Optional[str] = Field(default=None, description="Reason for fallback (if used)")
    rationale: str = Field(..., description="Human-readable explanation of routing decision")
    suggested_personas: List[str] = Field(default_factory=list, description="Alternative personas that could handle the request")
    estimated_latency_ms: Optional[float] = Field(default=None, description="Estimated processing time for target persona")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="Additional routing metadata")


class BatchRouteRequest(BaseModel):
    """Batch routing request."""

    batch_id: str = Field(..., description="Unique batch identifier")
    requests: List[RouteRequest] = Field(..., min_length=1, max_length=100, description="List of routing requests")

    @field_validator("requests")
    @classmethod
    def validate_requests(cls, v: List[RouteRequest]) -> List[RouteRequest]:
        """Validate batch size."""
        if len(v) > 100:
            raise ValueError("Batch size cannot exceed 100 requests")
        return v


class BatchRouteResponse(BaseModel):
    """Batch routing response."""

    batch_id: str = Field(..., description="Echo of the batch ID")
    results: List[RouteResponse] = Field(default_factory=list, description="Successful routing results")
    errors: List[Dict[str, Any]] = Field(default_factory=list, description="Failed routing attempts")
    total_count: int = Field(..., description="Total requests in batch")
    success_count: int = Field(..., description="Number of successful routes")
    error_count: int = Field(..., description="Number of failed routes")
    processing_time_ms: float = Field(..., description="Total batch processing time")


class HealthResponse(BaseModel):
    """Health check response."""

    status: str = Field(..., description="Health status: pass, fail, or warn")
    version: str = Field(..., description="Service version")
    persona_id: str = Field(..., description="Persona identifier")
    checks: Dict[str, Any] = Field(default_factory=dict, description="Individual check results")
    response_time_ms: float = Field(..., description="Response time in milliseconds")


class PersonaInfo(BaseModel):
    """Persona information."""

    id: str = Field(..., description="Persona identifier")
    name: str = Field(..., description="Persona display name")
    tier: str = Field(..., description="Persona tier: platform, domain, governance")
    skills: List[str] = Field(default_factory=list, description="Primary skills")
    slo_latency_ms: float = Field(..., description="SLO latency target in milliseconds")
    slo_availability: float = Field(..., description="SLO availability target percentage")
