"""P1 Router — Domain Models.

Pydantic models for internal domain logic.
"""
from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class ClassificationResult(BaseModel):
    """Intent classification result.

    This is the core output of the routing decision engine.
    """

    target_persona: str = Field(..., description="Selected persona ID (e.g., 'd2', 'g1')")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Classification confidence (0.0-1.0)")
    rationale: str = Field(..., description="Human-readable explanation of the routing decision")
    suggested_personas: List[str] = Field(default_factory=list, description="Alternative personas that could handle the request")
    estimated_latency_ms: Optional[float] = Field(default=None, description="Estimated processing time for the target persona")
    fallback_reason: Optional[str] = Field(default=None, description="Reason for fallback routing (if used)")


class PersonaProfile(BaseModel):
    """Persona profile for routing decisions.

    Contains metadata about each persona's capabilities and performance.
    """

    id: str = Field(..., description="Persona identifier")
    name: str = Field(..., description="Persona display name")
    tier: str = Field(..., description="Persona tier: platform, domain, governance")
    skills: List[str] = Field(default_factory=list, description="Primary skills")
    slo_latency_ms: float = Field(..., description="SLO latency target in milliseconds")
    confidence_weight: float = Field(default=1.0, description="Weight in ensemble scoring")
    description: Optional[str] = Field(default=None, description="Persona description")


class RoutingHistory(BaseModel):
    """Routing history entry for episodic memory.

    Records past routing decisions for learning and optimization.
    """

    request_id: str = Field(..., description="Original request ID")
    user_request: str = Field(..., description="User's request text")
    target_persona: str = Field(..., description="Selected persona")
    confidence: float = Field(..., description="Confidence at routing time")
    actual_persona: Optional[str] = Field(default=None, description="Persona that actually handled the request (feedback)")
    user_satisfaction: Optional[float] = Field(default=None, ge=0.0, le=5.0, description="User satisfaction rating (0-5)")
    timestamp: Optional[str] = Field(default=None, description="ISO 8601 timestamp")
    context: Optional[dict] = Field(default=None, description="Conversation context at routing time")
