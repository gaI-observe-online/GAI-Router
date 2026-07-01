"""P1 Router — Configuration and Settings.

Pydantic v2 Settings with environment-based configuration.
Supports .env files, environment variables, and type validation.
"""
from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    All settings can be overridden via environment variables or .env file.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = Field(default="p1-router", description="Service name")
    app_version: str = Field(default="1.0.0", description="Service version")
    persona_id: str = Field(default="p1", description="Fleet persona identifier")
    environment: str = Field(default="development", description="Runtime environment")

    # Server
    host: str = Field(default="0.0.0.0", description="Server bind host")
    port: int = Field(default=8000, description="Server port")
    workers: int = Field(default=1, description="Uvicorn worker processes")
    reload: bool = Field(default=False, description="Auto-reload in development")

    # CORS
    cors_origins: List[str] = Field(default=["*"], description="Allowed CORS origins")

    # Security
    jwt_algorithm: str = Field(default="RS256", description="JWT signing algorithm")
    jwt_public_key: str = Field(default="", description="JWT public key for verification")
    jwt_audience: str = Field(default="gai-observe", description="JWT audience claim")
    jwt_issuer: str = Field(default="keycloak", description="JWT issuer claim")
    require_auth: bool = Field(default=False, description="Enforce authentication")

    # Router-specific
    classifier_model: str = Field(
        default="naive_bayes",
        description="Intent classification model: naive_bayes, transformer, or ensemble",
    )
    confidence_threshold: float = Field(
        default=0.75,
        ge=0.0,
        le=1.0,
        description="Minimum confidence score for routing decision",
    )
    fallback_persona: str = Field(
        default="g1",
        description="Default persona when confidence is below threshold",
    )
    max_request_size: int = Field(
        default=1048576,
        description="Maximum request body size in bytes",
    )
    rate_limit_requests: int = Field(
        default=1000,
        description="Rate limit: requests per minute",
    )

    # Memory
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        description="Redis connection URL for short-term memory",
    )
    postgres_url: str = Field(
        default="postgresql://user:pass@localhost:5432/gai_observe",
        description="PostgreSQL connection URL for long-term memory",
    )
    timescale_url: str = Field(
        default="postgresql://user:pass@localhost:5433/gai_observe",
        description="TimescaleDB connection URL for episodic memory",
    )

    # Observability
    log_level: str = Field(default="INFO", description="Logging level")
    log_format: str = Field(
        default="json",
        description="Log format: json or console",
    )
    metrics_port: int = Field(default=9090, description="Prometheus metrics port")
    tracing_enabled: bool = Field(default=False, description="Enable distributed tracing")
    jaeger_endpoint: str = Field(default="", description="Jaeger collector endpoint")

    # SLOs
    slo_latency_ms: float = Field(default=100.0, description="P99 latency target in ms")
    slo_availability: float = Field(default=99.99, description="Availability target percentage")

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, v: str) -> str:
        """Validate environment is one of allowed values."""
        allowed = {"development", "staging", "production"}
        if v.lower() not in allowed:
            raise ValueError(f"environment must be one of {allowed}")
        return v.lower()

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: str | List[str]) -> List[str]:
        """Parse CORS origins from comma-separated string or list."""
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v

    @field_validator("classifier_model")
    @classmethod
    def validate_classifier(cls, v: str) -> str:
        """Validate classifier model choice."""
        allowed = {"naive_bayes", "transformer", "ensemble"}
        if v.lower() not in allowed:
            raise ValueError(f"classifier_model must be one of {allowed}")
        return v.lower()


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance.

    Returns:
        Settings instance loaded from environment.
    """
    return Settings()
