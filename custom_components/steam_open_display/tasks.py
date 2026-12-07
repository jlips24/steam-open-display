"""Background task creation interface."""

import asyncio

from collections.abc import Coroutine
from typing import Any, Protocol


class TaskFactory(Protocol):
    """Create an owned background task."""

    def __call__(
        self,
        coroutine: Coroutine[Any, Any, None],
        *,
        name: str,
    ) -> asyncio.Task[None]:
        ...


def create_background_task(
    coroutine: Coroutine[Any, Any, None],
    *,
    name: str,
) -> asyncio.Task[None]:
    """Default task factory for standalone operation."""

    return asyncio.create_task(
        coroutine,
        name=name,
    )
