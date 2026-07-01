"""P1 Router — Tests.

pytest suite for intent classification, routing, health, and metrics.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from p1_router.main import create_app
from p1_router.domain.router_logic import IntentClassifier
from p1_router.domain.router_models import ClassificationResult
from p1_router.api.schemas import RouteRequest, RouteResponse, BatchRouteRequest
from p1_router.core.config import Settings


@pytest.fixture
def app():
    """Create test app with default settings."""
    return create_app()


@pytest.fixture
def client(app):
    """Create test client."""
    return TestClient(app)


@pytest.fixture
def classifier():
    """Create and load intent classifier."""
    import asyncio
    c = IntentClassifier(model="keyword")
    asyncio.get_event_loop().run_until_complete(c.load())
    return c


class TestHealthEndpoints:
    """Test health check endpoints."""

    def test_health(self, client: TestClient) -> None:
        """Test liveness probe returns pass."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "pass"
        assert data["persona_id"] == "p1"

    def test_ready(self, client: TestClient) -> None:
        """Test readiness probe returns status."""
        response = client.get("/ready")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] in ("pass", "fail", "warn")
        assert "checks" in data

    def test_metrics(self, client: TestClient) -> None:
        """Test metrics endpoint returns Prometheus format."""
        response = client.get("/metrics")
        assert response.status_code == 200
        assert "text/plain" in response.headers["content-type"]
        assert "p1_router_" in response.text


class TestRoutingEndpoints:
    """Test routing API endpoints."""

    def test_route_security_request(self, client: TestClient) -> None:
        """Test routing a security-related request to D2."""
        payload = {
            "request_id": "test-001",
            "user_request": "scan for vulnerabilities in our codebase",
            "context": {},
        }
        response = client.post("/api/v1/route", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["target_persona"] == "d2"
        assert data["confidence"] > 0.5
        assert data["request_id"] == "test-001"

    def test_route_code_request(self, client: TestClient) -> None:
        """Test routing a code generation request to D9."""
        payload = {
            "request_id": "test-002",
            "user_request": "generate a Python function to parse JSON",
            "context": {},
        }
        response = client.post("/api/v1/route", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["target_persona"] == "d9"
        assert data["confidence"] > 0.5

    def test_route_compliance_request(self, client: TestClient) -> None:
        """Test routing compliance request to G1."""
        payload = {
            "request_id": "test-003",
            "user_request": "Is our system SOC 2 compliant?",
            "context": {},
        }
        response = client.post("/api/v1/route", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["target_persona"] == "g1"
        assert data["confidence"] > 0.5

    def test_route_with_forced_persona(self, client: TestClient) -> None:
        """Test routing with forced persona override."""
        payload = {
            "request_id": "test-004",
            "user_request": "generate code",
            "required_persona": "d8",
            "context": {},
        }
        response = client.post("/api/v1/route", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["target_persona"] == "d8"
        assert data["confidence"] == 1.0

    def test_route_fallback(self, client: TestClient) -> None:
        """Test fallback routing for ambiguous request."""
        payload = {
            "request_id": "test-005",
            "user_request": "hello world",
            "context": {},
        }
        response = client.post("/api/v1/route", json=payload)
        assert response.status_code == 200
        data = response.json()
        # Ambiguous request should fallback to G1 (default fallback)
        assert data["target_persona"] == "g1"
        assert data["fallback_used"] is True
        assert data["fallback_reason"] is not None

    def test_route_invalid_request(self, client: TestClient) -> None:
        """Test validation error for invalid request."""
        payload = {
            "request_id": "test-006",
            "user_request": "",  # Empty — invalid
        }
        response = client.post("/api/v1/route", json=payload)
        assert response.status_code == 422

    def test_batch_route(self, client: TestClient) -> None:
        """Test batch routing."""
        payload = {
            "batch_id": "batch-001",
            "requests": [
                {
                    "request_id": "batch-001-a",
                    "user_request": "scan for vulnerabilities",
                    "context": {},
                },
                {
                    "request_id": "batch-001-b",
                    "user_request": "generate Python code",
                    "context": {},
                },
            ],
        }
        response = client.post("/api/v1/route/batch", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["batch_id"] == "batch-001"
        assert data["total_count"] == 2
        assert data["success_count"] == 2
        assert data["error_count"] == 0
        assert len(data["results"]) == 2

    def test_list_personas(self, client: TestClient) -> None:
        """Test persona catalog endpoint."""
        response = client.get("/api/v1/personas")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) > 0
        assert all("id" in p and "name" in p for p in data)


class TestIntentClassifier:
    """Test intent classification logic."""

    @pytest.mark.asyncio
    async def test_classify_security(self, classifier: IntentClassifier) -> None:
        """Test security request classification."""
        result = await classifier.classify(
            request="scan for vulnerabilities in our API",
            context={},
            required_persona=None,
        )
        assert isinstance(result, ClassificationResult)
        assert result.target_persona == "d2"
        assert result.confidence > 0.5

    @pytest.mark.asyncio
    async def test_classify_code(self, classifier: IntentClassifier) -> None:
        """Test code generation classification."""
        result = await classifier.classify(
            request="generate a function to validate email addresses",
            context={},
            required_persona=None,
        )
        assert result.target_persona == "d9"
        assert result.confidence > 0.5

    @pytest.mark.asyncio
    async def test_classify_forced(self, classifier: IntentClassifier) -> None:
        """Test forced persona override."""
        result = await classifier.classify(
            request="any text",
            context={},
            required_persona="d3",
        )
        assert result.target_persona == "d3"
        assert result.confidence == 1.0

    @pytest.mark.asyncio
    async def test_classify_fallback(self, classifier: IntentClassifier) -> None:
        """Test fallback for ambiguous request."""
        result = await classifier.classify(
            request="hello",
            context={},
            required_persona=None,
        )
        assert result.confidence == 0.0
        assert result.fallback_reason is not None

    @pytest.mark.asyncio
    async def test_keyword_scores(self, classifier: IntentClassifier) -> None:
        """Test keyword-based scoring."""
        scores = classifier._keyword_classify("security vulnerability scan")
        assert "d2" in scores
        assert scores["d2"] > 0.0


class TestRequestValidation:
    """Test request/response validation."""

    def test_route_request_valid(self) -> None:
        """Test valid route request creation."""
        req = RouteRequest(
            request_id="test-007",
            user_request="Test request",
            priority="normal",
        )
        assert req.request_id == "test-007"
        assert req.priority == "normal"

    def test_route_request_invalid_priority(self) -> None:
        """Test invalid priority raises error."""
        with pytest.raises(ValueError):
            RouteRequest(
                request_id="test-008",
                user_request="Test",
                priority="invalid",
            )

    def test_route_request_too_long(self) -> None:
        """Test request too long raises error."""
        with pytest.raises(ValueError):
            RouteRequest(
                request_id="test-009",
                user_request="x" * 10001,  # Exceeds max_length=10000
            )


class TestCircuitBreaker:
    """Test circuit breaker functionality."""

    @pytest.mark.asyncio
    async def test_circuit_closed(self) -> None:
        """Test circuit breaker in closed state."""
        from p1_router.core.circuit_breaker import CircuitBreaker

        breaker = CircuitBreaker(name="test", failure_threshold=3)
        assert breaker.is_closed

        async def success_fn():
            return "ok"

        result = await breaker.call(success_fn)
        assert result == "ok"
        assert breaker.is_closed

    @pytest.mark.asyncio
    async def test_circuit_open(self) -> None:
        """Test circuit breaker opens after failures."""
        from p1_router.core.circuit_breaker import CircuitBreaker, CircuitBreakerOpen

        breaker = CircuitBreaker(name="test", failure_threshold=2, recovery_timeout=0.1)

        async def fail_fn():
            raise ValueError("fail")

        # First failure
        with pytest.raises(ValueError):
            await breaker.call(fail_fn)
        assert breaker.is_closed

        # Second failure — circuit opens
        with pytest.raises(ValueError):
            await breaker.call(fail_fn)
        assert breaker.is_open

        # Third call — circuit open, fast fail
        with pytest.raises(CircuitBreakerOpen):
            await breaker.call(fail_fn)

    @pytest.mark.asyncio
    async def test_circuit_half_open(self) -> None:
        """Test circuit breaker transitions to half-open."""
        from p1_router.core.circuit_breaker import CircuitBreaker, CircuitBreakerOpen

        breaker = CircuitBreaker(name="test", failure_threshold=1, recovery_timeout=0.1)

        async def fail_fn():
            raise ValueError("fail")

        async def success_fn():
            return "ok"

        # Open the circuit
        with pytest.raises(ValueError):
            await breaker.call(fail_fn)
        assert breaker.is_open

        # Wait for recovery timeout
        import asyncio
        await asyncio.sleep(0.2)

        # Should be half-open now
        result = await breaker.call(success_fn)
        assert result == "ok"
