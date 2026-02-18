"""Timing utilities for performance monitoring."""

import logging
import time
from collections.abc import Callable
from functools import wraps
from typing import Any
from typing import TypeVar

# Type variable for function return type
F = TypeVar("F", bound=Callable[..., Any])


def log_timing(operation_name: str) -> Callable[[F], F]:
    """Decorator to log execution time of functions.

    This decorator measures the execution time of a function and logs it
    using the logger from the function's module. Logs are emitted at INFO
    level for successful operations and ERROR level for failures.

    Args:
        operation_name: Human-readable name for the operation being timed

    Returns:
        Decorator function that wraps the target function

    Example:
        ```python
        from src.common.timing import log_timing


        class MyService:
            @log_timing("Database query")
            def query_database(self, query: str) -> List[dict]:
                # ... operation code
                return results
        ```

        This will log:
        ```
        {
            "ts": "...",
            "level": "INFO",
            "logger": "my_module",
            "message": "Database query completed",
            "operation": "Database query",
            "duration_seconds": 1.23,
        }
        ```
    """

    def decorator(func: F) -> F:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            # Get logger from the function's module
            logger = logging.getLogger(func.__module__)

            # Start timing
            start_time = time.perf_counter()

            try:
                # Execute function
                result = func(*args, **kwargs)

                # Calculate elapsed time in seconds
                elapsed_seconds = time.perf_counter() - start_time

                # Log success
                logger.info(
                    f"{operation_name} completed",
                    extra={
                        "operation": operation_name,
                        "duration_seconds": round(elapsed_seconds, 2),
                    },
                )

                return result

            except Exception as e:
                # Calculate elapsed time in seconds for failed operation
                elapsed_seconds = time.perf_counter() - start_time

                # Log failure with timing
                logger.error(
                    f"{operation_name} failed",
                    extra={
                        "operation": operation_name,
                        "duration_seconds": round(elapsed_seconds, 2),
                        "error": str(e),
                    },
                )

                # Re-raise the exception
                raise

        return wrapper  # type: ignore

    return decorator
