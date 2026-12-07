import asyncio
import logging

from dataclasses import dataclass, replace

from ..tasks import TaskFactory, create_background_task

from .metadata import (
    get_game_metadata,
    get_achievement_progress,
)

_LOGGER = logging.getLogger(__name__)

DEFAULT_REFRESH_INTERVAL = 30


@dataclass(frozen=True, slots=True)
class MetadataState:
    app_id: int | None = None
    name: str | None = None
    achievements_unlocked: int | None = None
    achievements_total: int | None = None


class MetadataManager:
    def __init__(
        self,
        refresh_interval=DEFAULT_REFRESH_INTERVAL,
        *,
        task_factory: TaskFactory = create_background_task,
    ):
        if refresh_interval < 0:
            raise ValueError("Invalid refresh interval")

        self._task_factory = task_factory
        self.refresh_interval = refresh_interval
        self._state = MetadataState()
        self._client = None
        self._task = None
        self._tasks = set()
        self._lock = asyncio.Lock()
        self._listeners = set()
        self._generation = 0

    @property
    def state(self):
        return self._state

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
                _LOGGER.exception("Metadata listener failed")

    def set_game(self, client, app_id):
        if (
            client is self._client
            and app_id == self._state.app_id
        ):
            return

        self._generation += 1
        generation = self._generation

        previous = self._task

        if previous is not None:
            previous.cancel()

        self._client = client
        self._publish(MetadataState(app_id=app_id))

        self._task = None

        if client is None or not app_id:
            return

        self._task = self._task_factory(
            self._transition(
                client,
                app_id,
                generation,
            ),
            name="steam_open_display_metadata",
        )
        self._tasks.add(self._task)
        self._task.add_done_callback(self._tasks.discard)

    def disconnect(self):
        self.set_game(None, None)

    async def stop(self):
        self.disconnect()

        if self._tasks:
            await asyncio.gather(
                *tuple(self._tasks),
                return_exceptions=True,
            )

        self._task = None

    def _is_current(self, generation):
        return generation == self._generation

    async def _transition(
        self,
        client,
        app_id,
        generation,
    ):
        async with self._lock:
            if not self._is_current(generation):
                return

            if client is None or not app_id:
                return

            await self._run(client, app_id, generation)

    async def _refresh_name(
        self, client, app_id, generation
    ):
        try:
            metadata = await get_game_metadata(
                client, app_id
            )

            if self._is_current(generation):
                self._publish(
                    replace(
                        self._state,
                        name=metadata.name,
                    )
                )

        except Exception as exc:
            _LOGGER.warning(
                "Game metadata request failed: %s",
                type(exc).__name__,
            )

    async def _refresh_achievements(
        self, client, app_id, generation
    ):
        try:
            progress = await get_achievement_progress(
                client, app_id
            )

            if self._is_current(generation):
                self._publish(
                    replace(
                        self._state,
                        achievements_unlocked=progress.unlocked,
                        achievements_total=progress.total,
                    )
                )

        except Exception as exc:
            _LOGGER.warning(
                "Achievement request failed: %s",
                type(exc).__name__,
            )

    async def _run(self, client, app_id, generation):
        async with asyncio.TaskGroup() as group:
            group.create_task(
                self._refresh_name(
                    client, app_id, generation
                )
            )
            group.create_task(
                self._refresh_achievements(
                    client, app_id, generation
                )
            )

        if self.refresh_interval == 0:
            return

        while self._is_current(generation):
            await asyncio.sleep(self.refresh_interval)

            if not self._is_current(generation):
                return

            await self._refresh_achievements(
                client, app_id, generation
            )
