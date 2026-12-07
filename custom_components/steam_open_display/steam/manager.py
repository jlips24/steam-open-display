import asyncio
import logging
import random
import time

from dataclasses import replace

import aiohttp

from ..tasks import TaskFactory, create_background_task
from .client import SteamClient
from .metadata_manager import MetadataManager
from .models import (
    ConnectionState,
    SteamState,
    SteamAuthenticationError,
)


_LOGGER = logging.getLogger(__name__)

AUTH_FAILURES = frozenset({5, 26, 27})
ACCOUNT_FAILURES = frozenset({43})
EXTENDED_BACKOFF = frozenset({6, 34, 50, 84})


class SteamConnectionManager:
    def __init__(
        self,
        refresh_token,
        refresh_interval=30,
        *,
        task_factory: TaskFactory = create_background_task,
    ):
        self._refresh_token = refresh_token
        self._task_factory = task_factory
        self.metadata = MetadataManager(
            refresh_interval,
            task_factory=task_factory,
        )
        self._client = None
        self._state = SteamState()
        self._listeners = set()
        self._task = None
        self._connected_at = None

    @property
    def state(self):
        return self._state

    @property
    def running(self):
        return (
            self._task is not None
            and not self._task.done()
        )

    def subscribe(self, callback):
        self._listeners.add(callback)

        def unsubscribe():
            self._listeners.discard(callback)

        return unsubscribe

    def _publish(self, state):
        if state == self._state:
            return

        self._state = state

        for callback in tuple(self._listeners):
            try:
                callback(state)
            except Exception:
                _LOGGER.exception(
                    "Steam state listener failed"
                )

    def _set_connection(self, connection):
        if connection != ConnectionState.CONNECTED:
            self.metadata.disconnect()

        self._publish(
            replace(self._state, connection=connection)
        )

    def _on_gameplay_state(self, app_id, playing_blocked):
        self.metadata.set_game(self._client, app_id)

        if self._connected_at is None:
            self._connected_at = time.monotonic()

        self._publish(
            SteamState(
                connection=ConnectionState.CONNECTED,
                app_id=app_id,
                playing_blocked=playing_blocked,
            )
        )

    def start(self):
        if self.running:
            return

        self._task = self._task_factory(
            self._run(),
            name="steam_open_display_connection",
        )

    async def stop(self):
        task = self._task
        self._task = None

        if task is not None:
            task.cancel()
            await asyncio.gather(
                task,
                return_exceptions=True,
            )

        self._set_connection(
            ConnectionState.DISCONNECTED
        )
        await self.metadata.stop()

    async def _run(self):
        delay = 1.0

        try:
            while True:
                self._connected_at = None

                self._set_connection(
                    ConnectionState.CONNECTING
                )

                client = SteamClient(
                    self._refresh_token,
                    on_state=self._on_gameplay_state,
                )

                self._client = client
                minimum_delay = 0.0

                try:
                    await client.run()

                except SteamAuthenticationError as exc:
                    if exc.result in AUTH_FAILURES:
                        self._set_connection(
                            ConnectionState.AUTHENTICATION_REQUIRED
                        )
                        return

                    if exc.result in ACCOUNT_FAILURES:
                        _LOGGER.error(
                            "Steam account unavailable: %s",
                            exc.result,
                        )
                        self._set_connection(
                            ConnectionState.DISCONNECTED
                        )
                        return

                    if exc.result in EXTENDED_BACKOFF:
                        minimum_delay = 60.0

                    _LOGGER.warning(
                        "Steam session rejected: %s",
                        exc.result,
                    )

                except (
                    aiohttp.ClientError,
                    OSError,
                    TimeoutError,
                ) as exc:
                    _LOGGER.warning(
                        "Steam connection failed: %s",
                        type(exc).__name__,
                    )

                if (
                    self._connected_at is not None
                    and time.monotonic()
                    - self._connected_at >= 60
                ):
                    delay = 1.0

                self._set_connection(
                    ConnectionState.DISCONNECTED
                )

                wait = max(
                    minimum_delay,
                    min(
                        60.0,
                        delay * random.uniform(0.8, 1.2),
                    ),
                )

                _LOGGER.info(
                    "Reconnecting in %.1fs", wait
                )

                await asyncio.sleep(wait)

                delay = min(delay * 2, 60.0)

        finally:
            if (
                self._state.connection
                != ConnectionState.AUTHENTICATION_REQUIRED
            ):
                self._set_connection(
                    ConnectionState.DISCONNECTED
                )
