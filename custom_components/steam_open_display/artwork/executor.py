"""Cancellation-safe execution of persistent artwork operations."""

import asyncio
import logging

from collections.abc import Awaitable, Callable
from typing import Any


_LOGGER = logging.getLogger(__name__)


async def run_persistent_operation(
    executor: Callable[..., Awaitable[Any]],
    function: Callable[..., Any],
    *args: Any,
) -> Any:
    """Finish an outstanding operation before propagating cancellation."""

    operation = asyncio.ensure_future(
        executor(function, *args)
    )

    try:
        return await asyncio.shield(operation)

    except asyncio.CancelledError:
        # Shield the underlying operation from repeated cancellation
        # while waiting for it to finish.
        while not operation.done():
            try:
                await asyncio.shield(operation)
            except asyncio.CancelledError:
                continue
            except Exception:
                break

        if not operation.cancelled():
            error = operation.exception()

            if error is not None:
                _LOGGER.warning(
                    "Persistent artwork operation failed during "
                    "cancellation: %s",
                    type(error).__name__,
                )

        raise
