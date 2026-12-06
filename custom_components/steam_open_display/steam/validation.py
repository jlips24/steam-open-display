"""Validate Steam credentials."""

import asyncio

from .client import SteamClient


async def validate_token(token: str) -> None:
    """Verify authentication and initial gameplay state."""

    ready = asyncio.Event()

    def on_state(app_id, blocked):
        ready.set()

    client = SteamClient(token, on_state=on_state)

    task = asyncio.create_task(client.run())
    waiter = asyncio.create_task(ready.wait())

    try:
        async with asyncio.timeout(30):
            done, _ = await asyncio.wait(
                {task, waiter},
                return_when=asyncio.FIRST_COMPLETED,
            )

            if task in done:
                await task

            if not ready.is_set():
                raise ConnectionError(
                    "Initial gameplay state not received"
                )

    finally:
        task.cancel()
        waiter.cancel()

        await asyncio.gather(
            task,
            waiter,
            return_exceptions=True,
        )
