"""Bridge Steam presence and metadata to artwork requests."""

import asyncio

from ..steam.manager import SteamConnectionManager
from .manager import ArtworkManager


class ArtworkBridge:
    """Coordinate Steam state with artwork generation."""

    def __init__(
        self,
        steam: SteamConnectionManager,
        artwork: ArtworkManager,
    ) -> None:
        self._steam = steam
        self._artwork = artwork

        self._unsubscribers = []
        self._pending: asyncio.Handle | None = None
        self._running = False

    def start(self) -> None:
        """Subscribe to presence and metadata changes."""

        if self._running:
            return

        self._running = True

        self._unsubscribers = [
            self._steam.subscribe(self._schedule),
            self._steam.metadata.subscribe(self._schedule),
        ]

        self._schedule()

    def stop(self) -> None:
        """Remove subscriptions and pending callbacks."""

        self._running = False

        for unsubscribe in self._unsubscribers:
            unsubscribe()

        self._unsubscribers.clear()

        if self._pending is not None:
            self._pending.cancel()
            self._pending = None

    def _schedule(self, _state=None) -> None:
        """Coalesce synchronous Steam state changes."""

        if not self._running:
            return

        if self._pending is not None:
            return

        self._pending = (
            asyncio.get_running_loop().call_soon(
                self._reconcile
            )
        )

    def _reconcile(self) -> None:
        """Request artwork using consistent Steam state."""

        self._pending = None

        if not self._running:
            return

        presence = self._steam.state
        metadata = self._steam.metadata.state

        if not presence.available or not presence.app_id:
            self._artwork.set_game(None)
            return

        app_id = presence.app_id

        unlocked = None
        total = None
        game_name = None

        if metadata.app_id == app_id:
            unlocked = metadata.achievements_unlocked
            total = metadata.achievements_total
            game_name = metadata.name

        self._artwork.set_game(
            app_id,
            unlocked,
            total,
            game_name,
        )
