"""Asynchronous artwork lifecycle management."""

import asyncio
import logging

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from ..tasks import TaskFactory, create_background_task
from .executor import run_persistent_operation
from .cache import ArtworkCache, CachedArtwork
from .service import ArtworkService, Executor
from .settings import ArtworkSettings
from .steamgriddb import (
    SteamGridDBAuthenticationError,
    SteamGridDBRateLimitError,
)

_LOGGER = logging.getLogger(__name__)

INITIAL_RETRY_DELAY = 5
MAX_RETRY_DELAY = 300
RATE_LIMIT_DELAY = 60
MISSING_ARTWORK_DELAY = 900


class ArtworkStatus(StrEnum):
    IDLE = "idle"
    LOADING = "loading"
    READY = "ready"
    NO_ARTWORK = "no_artwork"
    ERROR = "error"
    AUTHENTICATION_REQUIRED = "authentication_required"


@dataclass(frozen=True, slots=True)
class ArtworkState:
    """Published artwork state."""

    status: ArtworkStatus = ArtworkStatus.IDLE
    app_id: int | None = None
    png: bytes | None = None
    revision: int = 0


@dataclass(frozen=True, slots=True)
class ArtworkRequest:
    """Desired artwork for the active game."""

    app_id: int
    settings: ArtworkSettings
    unlocked: int | None = None
    total: int | None = None
    game_name: str | None = None


class ArtworkManager:
    """Serialize artwork preparation and publication."""

    def __init__(
        self,
        service: ArtworkService,
        cache: ArtworkCache,
        executor: Executor,
        settings: ArtworkSettings,
        *,
        publisher: Callable[[bytes], bool] | None = None,
        task_factory: TaskFactory = create_background_task,
    ):
        self._task_factory = task_factory
        self._publisher = publisher
        self._service = service
        self._cache = cache
        self._executor = executor
        self._settings = settings

        self._state = ArtworkState()
        self._cached: CachedArtwork | None = None
        self._request: ArtworkRequest | None = None

        self._listeners = set()
        self._wake = asyncio.Event()
        self._task: asyncio.Task | None = None

        self._generation = 0
        self._stopping = False
        self._authentication_failed = False

    @property
    def state(self) -> ArtworkState:
        return self._state

    def subscribe(
        self,
        listener: Callable[[ArtworkState], None],
    ) -> Callable[[], None]:
        self._listeners.add(listener)

        def unsubscribe():
            self._listeners.discard(listener)

        return unsubscribe

    def _publish(
        self,
        status: ArtworkStatus,
        artwork: CachedArtwork | None = None,
    ) -> None:
        previous = self._state

        app_id = (
            artwork.app_id
            if artwork is not None
            else previous.app_id
        )

        png = (
            artwork.current
            if artwork is not None
            else previous.png
        )

        changed = (
            app_id != previous.app_id
            or png != previous.png
        )

        state = ArtworkState(
            status=status,
            app_id=app_id,
            png=png,
            revision=previous.revision + int(changed),
        )

        if state == previous:
            return

        self._state = state

        for listener in tuple(self._listeners):
            try:
                listener(state)
            except Exception:
                _LOGGER.exception("Artwork listener failed")

    def set_game(
        self,
        app_id: int | None,
        unlocked: int | None = None,
        total: int | None = None,
        game_name: str | None = None,
    ) -> None:
        """Update desired artwork without starting another worker."""

        if self._stopping:
            return

        request = (
            ArtworkRequest(
                app_id=app_id,
                settings=self._settings,
                unlocked=unlocked,
                total=total,
                game_name=game_name,
            )
            if app_id is not None and app_id > 0
            else None
        )

        if request == self._request:
            return

        self._request = request
        self._generation += 1
        self._wake.set()

        if request is None:
            self._publish(ArtworkStatus.IDLE)

    def update_settings(
        self,
        settings: ArtworkSettings,
    ) -> None:
        """Apply a new output profile."""

        if self._settings == settings:
            return

        self._settings = settings

        if self._request is not None:
            self.set_game(
                self._request.app_id,
                self._request.unlocked,
                self._request.total,
                self._request.game_name,
            )

    async def start(self) -> None:
        """Restore cached artwork and start the worker."""

        if self._task is not None:
            return

        self._stopping = False

        self._cached = await self._executor(
            self._cache.load
        )

        if self._cached is not None:
            try:
                await self._publish_media(
                    self._cached.current
                )
            except OSError as error:
                _LOGGER.warning(
                    "Unable to restore artwork media: %s",
                    type(error).__name__,
                )
                self._publish(ArtworkStatus.ERROR)
            else:
                self._publish(
                    ArtworkStatus.IDLE,
                    self._cached,
                )

        self._task = self._task_factory(
            self._run(),
            name="steam_open_display_artwork",
        )

        self._wake.set()

    async def stop(self) -> None:
        """Stop without abandoning outstanding executor work."""

        self._stopping = True
        self._generation += 1
        self._wake.set()

        if self._task is not None:
            task = self._task

            try:
                await asyncio.gather(
                    task,
                    return_exceptions=True,
                )
            finally:
                if task.done():
                    self._task = None

    async def _publish_media(
        self,
        png: bytes,
    ) -> None:
        """Publish the media file before announcing artwork."""

        if self._publisher is not None:
            await run_persistent_operation(self._executor, self._publisher,
                png,
            )

    async def _wait(
        self,
        delay: float | None = None,
    ) -> None:
        """Wait for a changed request or retry deadline."""

        if delay is None:
            await self._wake.wait()
            return

        try:
            async with asyncio.timeout(delay):
                await self._wake.wait()
        except TimeoutError:
            pass

    async def _run(self) -> None:
        """Process requests sequentially using retry deadlines."""

        loop = asyncio.get_running_loop()

        retry_delay = INITIAL_RETRY_DELAY
        retry_at = 0.0
        rate_limit_until = 0.0
        missing_until = None

        active_selection = None
        completed_generation = None

        working = self._cached

        while not self._stopping:
            self._wake.clear()

            request = self._request
            generation = self._generation

            if request is None:
                retry_delay = INITIAL_RETRY_DELAY
                retry_at = 0.0
                active_selection = None
                missing_until = None
                await self._wait()
                continue

            if self._authentication_failed:
                self._publish(
                    ArtworkStatus.AUTHENTICATION_REQUIRED
                )
                await self._wait()
                continue

            selection_key = (
                request.settings.selection_key(request.app_id),
                request.settings.logo_selection_key(request.app_id),
            )

            if selection_key != active_selection:
                active_selection = selection_key
                retry_delay = INITIAL_RETRY_DELAY
                retry_at = 0.0
                missing_until = None

            now = loop.time()

            deadline = max(
                retry_at,
                rate_limit_until,
            )

            if now < deadline:
                await self._wait(deadline - now)
                continue

            refresh_missing = (
                missing_until is not None
                and now >= missing_until
            )

            if (
                completed_generation == generation
                and not refresh_missing
            ):
                delay = (
                    max(0, missing_until - now)
                    if missing_until is not None
                    else None
                )

                await self._wait(delay)
                continue

            if (
                working is None
                or working.app_id != request.app_id
            ):
                working = self._cached

            # Preserve known achievement counts while waiting
            # for fresh metadata after launch or reconnection.
            if (
                request.unlocked is None
                and request.total is None
                and working is not None
                and working.app_id == request.app_id
            ):
                request = ArtworkRequest(app_id=request.app_id, settings=request.settings, unlocked=working.achievements_unlocked, total=working.achievements_total, game_name=request.game_name)


            self._publish(ArtworkStatus.LOADING)

            try:
                prepared = await self._service.prepare(request.app_id, request.settings, unlocked=request.unlocked, total=request.total, cached=working, game_name=request.game_name, refresh_missing=refresh_missing)

                working = prepared

                missing_background = (
                    request.settings.uses_artwork
                    and prepared.original_background is None
                )

                missing_logo = (
                    request.settings.uses_logo
                    and not prepared.embedded_logo
                    and prepared.logo is None
                )

                if missing_background or missing_logo:
                    if missing_until is None or refresh_missing:
                        missing_until = (
                            loop.time() + MISSING_ARTWORK_DELAY
                        )
                else:
                    missing_until = None

                if self._stopping:
                    break

                if generation != self._generation:
                    continue

                if prepared != self._cached:
                    await run_persistent_operation(self._executor, self._cache.save,
                        prepared,
                    )

                    self._cached = prepared

                if self._stopping:
                    break

                if generation != self._generation:
                    continue

                await self._publish_media(
                    prepared.current
                )

                if self._stopping:
                    break

                if generation != self._generation:
                    continue

                retry_delay = INITIAL_RETRY_DELAY
                retry_at = 0.0

                status = (
                    ArtworkStatus.NO_ARTWORK
                    if missing_background
                    else ArtworkStatus.READY
                )

                self._publish(status, prepared)

                completed_generation = generation

            except SteamGridDBAuthenticationError:
                self._authentication_failed = True

                if (
                    not self._stopping
                    and self._request is not None
                ):
                    self._publish(
                        ArtworkStatus.AUTHENTICATION_REQUIRED
                    )

                _LOGGER.warning(
                    "SteamGridDB API key rejected"
                )

            except Exception as error:
                if self._stopping:
                    break

                now = loop.time()

                if isinstance(
                    error,
                    SteamGridDBRateLimitError,
                ):
                    rate_limit_until = max(
                        rate_limit_until,
                        now + RATE_LIMIT_DELAY,
                    )

                retry_at = now + retry_delay

                retry_delay = min(
                    retry_delay * 2,
                    MAX_RETRY_DELAY,
                )

                if generation != self._generation:
                    continue

                self._publish(ArtworkStatus.ERROR)

                _LOGGER.warning(
                    "Artwork preparation failed: %s",
                    type(error).__name__,
                )
