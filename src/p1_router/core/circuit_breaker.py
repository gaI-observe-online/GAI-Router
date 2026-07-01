"""P1 Router — Circuit Breaker.

Circuit breaker pattern for resilience.
States: CLOSED (normal) → OPEN (fail fast) → HALF_OPEN (probe).
"""
from __future__ import annotations

import asyncio
import time
from enum import Enum
from typing import Optional, Callable, Any

import structlog

logger = structlog.get_logger()


class CircuitState(Enum):
    """Circuit breaker states."""

    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failing fast
    HALF_OPEN = "half_open"  # Testing if service recovered


class CircuitBreaker:
    """Async circuit breaker with automatic recovery.

    Example:
        breaker = CircuitBreaker(
            name="classifier_service",
            failure_threshold=5,
            recovery_timeout=30.0,
            half_open_max_calls=3,
        )

        try:
            result = await breaker.call(classify_intent, request)
        except CircuitBreakerOpen:
            # Fallback to degraded mode
            result = await fallback_classify(request)
    """

    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
        half_open_max_calls: int = 3,
        expected_exception: type[Exception] = Exception,
    ) -> None:
        """Initialize circuit breaker.

        Args:
            name: Circuit breaker name (for metrics/logging).
            failure_threshold: Number of failures before opening.
            recovery_timeout: Seconds before half-open probe.
            half_open_max_calls: Max calls in half-open state.
            expected_exception: Exception type that counts as failure.
        """
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls
        self.expected_exception = expected_exception

        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time: Optional[float] = None
        self._half_open_calls = 0
        self._lock = asyncio.Lock()

    @property
    def state(self) -> CircuitState:
        """Current circuit state."""
        return self._state

    @property
    def is_closed(self) -> bool:
        """Check if circuit is closed."""
        return self._state == CircuitState.CLOSED

    @property
    def is_open(self) -> bool:
        """Check if circuit is open."""
        return self._state == CircuitState.OPEN

    @property
    def is_half_open(self) -> bool:
        """Check if circuit is half-open."""
        return self._state == CircuitState.HALF_OPEN

    async def call(self, func: Callable[..., Any], *args, **kwargs) -> Any:
        """Call a function with circuit breaker protection.

        Args:
            func: Async function to call.
            *args: Function positional arguments.
            **kwargs: Function keyword arguments.

        Returns:
            Function result.

        Raises:
            CircuitBreakerOpen: If circuit is open.
            Exception: If function raises and circuit is not open.
        """
        async with self._lock:
            if self._state == CircuitState.OPEN:
                if self._should_attempt_reset():
                    self._state = CircuitState.HALF_OPEN
                    self._half_open_calls = 0
                    self._success_count = 0
                    logger.info(
                        "circuit_breaker.half_open",
                        name=self.name,
                    )
                else:
                    logger.warning(
                        "circuit_breaker.open",
                        name=self.name,
                        last_failure=self._last_failure_time,
                    )
                    raise CircuitBreakerOpen(
                        f"Circuit '{self.name}' is OPEN. "
                        f"Last failure: {self._last_failure_time}"
                    )

            elif self._state == CircuitState.HALF_OPEN:
                if self._half_open_calls >= self.half_open_max_calls:
                    logger.warning(
                        "circuit_breaker.half_open_exhausted",
                        name=self.name,
                    )
                    raise CircuitBreakerOpen(
                        f"Circuit '{self.name}' half-open calls exhausted."
                    )
                self._half_open_calls += 1

        # Call the function (outside lock)
        try:
            result = await func(*args, **kwargs)
            await self._on_success()
            return result
        except self.expected_exception as exc:
            await self._on_failure()
            raise

    async def _on_success(self) -> None:
        """Handle successful call."""
        async with self._lock:
            self._failure_count = 0
            if self._state == CircuitState.HALF_OPEN:
                self._success_count += 1
                if self._success_count >= self.half_open_max_calls:
                    self._state = CircuitState.CLOSED
                    self._half_open_calls = 0
                    logger.info(
                        "circuit_breaker.closed",
                        name=self.name,
                    )

    async def _on_failure(self) -> None:
        """Handle failed call."""
        async with self._lock:
            self._failure_count += 1
            self._last_failure_time = time.time()
            if self._state == CircuitState.HALF_OPEN:
                self._state = CircuitState.OPEN
                logger.warning(
                    "circuit_breaker.open_from_half",
                    name=self.name,
                    failure_count=self._failure_count,
                )
            elif self._failure_count >= self.failure_threshold:
                self._state = CircuitState.OPEN
                logger.warning(
                    "circuit_breaker.open",
                    name=self.name,
                    failure_count=self._failure_count,
                )

    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to attempt reset."""
        if self._last_failure_time is None:
            return True
        return (time.time() - self._last_failure_time) >= self.recovery_timeout


class CircuitBreakerOpen(Exception):
    """Exception raised when circuit breaker is open."""

    pass


# Global circuit breakers registry
_circuit_breakers: dict[str, CircuitBreaker] = {}


def get_circuit_breaker(name: str) -> CircuitBreaker:
    """Get or create a circuit breaker.

    Args:
        name: Circuit breaker name.

    Returns:
        Circuit breaker instance.
    """
    if name not in _circuit_breakers:
        _circuit_breakers[name] = CircuitBreaker(name=name)
    return _circuit_breakers[name]
