"""
Circuit Breaker implementation for external service calls.

Protects the application from cascading failures when Qwen AI or other
external services become unavailable.
"""
import asyncio
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional, TypeVar
from functools import wraps

from utils.logger import get_logger

logger = get_logger(__name__)


class CircuitState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"      # Normal operation, requests pass through
    OPEN = "open"          # Failure threshold exceeded, requests blocked
    HALF_OPEN = "half_open"  # Testing if service recovered


@dataclass
class CircuitBreakerConfig:
    """Configuration for circuit breaker behavior."""
    failure_threshold: int = 5        # Number of failures before opening circuit
    success_threshold: int = 2        # Number of successes in half-open to close
    timeout_seconds: float = 60.0     # Time to wait before trying again (open -> half-open)
    expected_exceptions: tuple = (Exception,)  # Exceptions that count as failures


@dataclass
class CircuitBreakerState:
    """Internal state of the circuit breaker."""
    state: CircuitState = CircuitState.CLOSED
    failure_count: int = 0
    success_count: int = 0
    last_failure_time: Optional[float] = None
    last_state_change: float = field(default_factory=time.time)


T = TypeVar('T')


class CircuitBreaker:
    """
    Circuit Breaker pattern implementation for resilient service calls.
    
    Usage:
        cb = CircuitBreaker("QwenAI", config)
        
        @cb.protect
        async def call_qwen_api(prompt: str) -> str:
            # ... API call logic
            return response
            
        # Or manually:
        result = await cb.execute(call_qwen_api, prompt)
    """
    
    def __init__(self, name: str, config: Optional[CircuitBreakerConfig] = None):
        self.name = name
        self.config = config or CircuitBreakerConfig()
        self._state = CircuitBreakerState()
        self._lock = asyncio.Lock()
    
    @property
    def state(self) -> CircuitState:
        """Get current circuit state."""
        return self._state.state
    
    @property
    def is_closed(self) -> bool:
        """Check if circuit is closed (normal operation)."""
        return self._state.state == CircuitState.CLOSED
    
    @property
    def is_open(self) -> bool:
        """Check if circuit is open (blocking requests)."""
        return self._state.state == CircuitState.OPEN
    
    @property
    def is_half_open(self) -> bool:
        """Check if circuit is half-open (testing recovery)."""
        return self._state.state == CircuitState.HALF_OPEN
    
    async def _check_state_transition(self) -> None:
        """Check and perform automatic state transitions."""
        async with self._lock:
            if self._state.state == CircuitState.OPEN:
                # Check if timeout has elapsed to transition to half-open
                if self._state.last_failure_time:
                    elapsed = time.time() - self._state.last_failure_time
                    if elapsed >= self.config.timeout_seconds:
                        logger.info(
                            f"CircuitBreaker[{self.name}]: Transitioning from OPEN to HALF_OPEN "
                            f"after {elapsed:.1f}s timeout"
                        )
                        self._state.state = CircuitState.HALF_OPEN
                        self._state.success_count = 0
                        self._state.last_state_change = time.time()
    
    async def _record_success(self) -> None:
        """Record a successful call."""
        async with self._lock:
            if self._state.state == CircuitState.HALF_OPEN:
                self._state.success_count += 1
                logger.debug(
                    f"CircuitBreaker[{self.name}]: Success {self._state.success_count}/"
                    f"{self.config.success_threshold} in HALF_OPEN state"
                )
                
                if self._state.success_count >= self.config.success_threshold:
                    logger.info(
                        f"CircuitBreaker[{self.name}]: Circuit CLOSED after "
                        f"{self._state.success_count} consecutive successes"
                    )
                    self._state.state = CircuitState.CLOSED
                    self._state.failure_count = 0
                    self._state.success_count = 0
                    self._state.last_state_change = time.time()
            
            elif self._state.state == CircuitState.CLOSED:
                # Reset failure count on success in closed state
                if self._state.failure_count > 0:
                    logger.debug(
                        f"CircuitBreaker[{self.name}]: Resetting failure count after success"
                    )
                    self._state.failure_count = 0
    
    async def _record_failure(self) -> None:
        """Record a failed call."""
        async with self._lock:
            self._state.failure_count += 1
            self._state.last_failure_time = time.time()
            
            if self._state.state == CircuitState.HALF_OPEN:
                # Immediately go back to open on any failure in half-open
                logger.warning(
                    f"CircuitBreaker[{self.name}]: Failure in HALF_OPEN state, "
                    f"reopening circuit"
                )
                self._state.state = CircuitState.OPEN
                self._state.success_count = 0
                self._state.last_state_change = time.time()
            
            elif self._state.state == CircuitState.CLOSED:
                if self._state.failure_count >= self.config.failure_threshold:
                    logger.error(
                        f"CircuitBreaker[{self.name}]: Circuit OPEN after "
                        f"{self._state.failure_count} consecutive failures"
                    )
                    self._state.state = CircuitState.OPEN
                    self._state.last_state_change = time.time()
    
    async def execute(
        self,
        func: Callable[..., Any],
        *args: Any,
        fallback: Optional[Callable[..., Any]] = None,
        **kwargs: Any
    ) -> Any:
        """
        Execute a function with circuit breaker protection.
        
        Args:
            func: Async function to execute
            *args: Positional arguments for func
            fallback: Optional fallback function if circuit is open
            **kwargs: Keyword arguments for func
        
        Returns:
            Result of func or fallback
        
        Raises:
            Exception: If circuit is open and no fallback provided,
                      or if func raises an exception
        """
        await self._check_state_transition()
        
        if self._state.state == CircuitState.OPEN:
            logger.warning(
                f"CircuitBreaker[{self.name}]: Circuit is OPEN, request blocked"
            )
            if fallback:
                logger.info(f"CircuitBreaker[{self.name}]: Executing fallback")
                return await fallback(*args, **kwargs) if asyncio.iscoroutinefunction(fallback) else fallback(*args, **kwargs)
            raise CircuitOpenError(f"Circuit breaker {self.name} is open")
        
        try:
            result = await func(*args, **kwargs) if asyncio.iscoroutinefunction(func) else func(*args, **kwargs)
            await self._record_success()
            return result
        
        except self.config.expected_exceptions as e:
            logger.error(
                f"CircuitBreaker[{self.name}]: Function failed with {type(e).__name__}: {e}"
            )
            await self._record_failure()
            
            if fallback:
                logger.info(f"CircuitBreaker[{self.name}]: Executing fallback after failure")
                return await fallback(*args, **kwargs) if asyncio.iscoroutinefunction(fallback) else fallback(*args, **kwargs)
            raise
    
    def protect(
        self,
        func: Optional[Callable[..., Any]] = None,
        fallback: Optional[Callable[..., Any]] = None
    ):
        """
        Decorator for protecting async functions with circuit breaker.
        
        Usage:
            @circuit_breaker.protect
            async def my_function():
                ...
            
            @circuit_breaker.protect(fallback=my_fallback)
            async def my_function():
                ...
        """
        def decorator(f: Callable[..., Any]) -> Callable[..., Any]:
            @wraps(f)
            async def wrapper(*args: Any, **kwargs: Any) -> Any:
                return await self.execute(f, *args, fallback=fallback, **kwargs)
            return wrapper
        
        if func is not None:
            return decorator(func)
        return decorator
    
    def get_stats(self) -> dict:
        """Get circuit breaker statistics."""
        return {
            "name": self.name,
            "state": self._state.state.value,
            "failure_count": self._state.failure_count,
            "success_count": self._state.success_count,
            "last_failure_time": self._state.last_failure_time,
            "last_state_change": self._state.last_state_change
        }


class CircuitOpenError(Exception):
    """Raised when circuit breaker is open and request is blocked."""
    pass


# Global circuit breaker instances for different services
qwen_circuit_breaker = CircuitBreaker(
    "QwenAI",
    CircuitBreakerConfig(
        failure_threshold=5,
        success_threshold=2,
        timeout_seconds=60.0,
        expected_exceptions=(Exception,)
    )
)
