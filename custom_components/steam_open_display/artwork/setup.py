"""Initialize artwork resources for a config entry."""

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import (
    async_get_clientsession,
)

from ..runtime import SteamRuntimeData
from ..tasks import TaskFactory

from .bridge import ArtworkBridge
from .config import parse_artwork_options
from .manager import ArtworkManager
from .service import ArtworkService
from .steamgriddb import SteamGridDBClient
from .steam_cdn import SteamCDNClient
from .assets import AssetResolver
from .storage import resolve_storage


def configure_artwork(
    hass: HomeAssistant,
    entry,
    runtime: SteamRuntimeData,
    task_factory: TaskFactory,
) -> None:
    """Configure optional artwork resources."""

    config = parse_artwork_options(entry.options)

    if not config.enabled:
        return

    storage = resolve_storage(
        hass.config.config_dir,
        hass.config.media_dirs,
        entry.entry_id,
    )

    steamgriddb = (
        SteamGridDBClient(
            async_get_clientsession(hass),
            config.api_key,
        )
        if config.api_key
        else None
    )

    resolver = AssetResolver(
        SteamCDNClient(),
        steamgriddb,
    )

    service = ArtworkService(
        resolver,
        hass.async_add_executor_job,
    )

    artwork = ArtworkManager(
        service,
        storage.create_cache(),
        hass.async_add_executor_job,
        config.settings,
        publisher=(
            storage.publish
            if storage.media_path is not None
            else None
        ),
        task_factory=task_factory,
    )

    bridge = ArtworkBridge(
        runtime.steam,
        artwork,
    )

    runtime.storage = storage
    runtime.media_source = storage.media_source
    runtime.artwork = artwork
    runtime.bridge = bridge
