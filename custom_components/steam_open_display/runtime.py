"""Runtime data for Steam Open Display."""

from dataclasses import dataclass

from .artwork.bridge import ArtworkBridge
from .artwork.manager import ArtworkManager
from .artwork.storage import ArtworkStorage
from .steam.manager import SteamConnectionManager


@dataclass(slots=True)
class SteamRuntimeData:
    """Runtime resources owned by a config entry."""

    steam: SteamConnectionManager
    artwork: ArtworkManager | None = None
    media_source: str | None = None
    storage: ArtworkStorage | None = None
    bridge: ArtworkBridge | None = None

    async def prepare(self) -> None:
        """Restore artwork before registering entities."""

        if self.artwork is not None:
            await self.artwork.start()

    def start(self) -> None:
        """Start subscriptions and Steam connectivity."""

        if self.bridge is not None:
            self.bridge.start()

        self.steam.start()

    async def stop(self) -> None:
        """Stop all integration workers."""

        if self.bridge is not None:
            self.bridge.stop()

        try:
            await self.steam.stop()
        finally:
            if self.artwork is not None:
                await self.artwork.stop()
