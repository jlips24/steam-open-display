"""Steam Open Display integration."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback

from .const import (
    CONF_REFRESH_TOKEN,
    CONF_ACHIEVEMENT_REFRESH_INTERVAL,
    DEFAULT_ACHIEVEMENT_REFRESH_INTERVAL,
)
from .artwork.executor import run_persistent_operation
from .artwork.setup import configure_artwork
from .artwork.storage import resolve_storage
from .runtime import SteamRuntimeData
from .steam.manager import SteamConnectionManager
from .steam.models import ConnectionState, SteamState


type SteamConfigEntry = ConfigEntry[SteamRuntimeData]

PLATFORMS = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.IMAGE,
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SteamConfigEntry,
) -> bool:
    """Set up Steam Open Display."""

    def task_factory(coroutine, *, name):
        return entry.async_create_background_task(
            hass,
            coroutine,
            name,
            eager_start=False,
        )

    manager = SteamConnectionManager(
        entry.data[CONF_REFRESH_TOKEN],
        refresh_interval=entry.options.get(
            CONF_ACHIEVEMENT_REFRESH_INTERVAL,
            DEFAULT_ACHIEVEMENT_REFRESH_INTERVAL,
        ),
        task_factory=task_factory,
    )

    runtime = SteamRuntimeData(steam=manager)

    entry.runtime_data = runtime

    @callback
    def handle_state(state: SteamState) -> None:
        if (
            state.connection
            == ConnectionState.AUTHENTICATION_REQUIRED
        ):
            entry.async_start_reauth(hass)

    unsubscribe = manager.subscribe(handle_state)

    try:
        configure_artwork(
            hass,
            entry,
            runtime,
            task_factory,
        )

        await runtime.prepare()

        await hass.config_entries.async_forward_entry_setups(
            entry,
            PLATFORMS,
        )

        runtime.start()

    except BaseException:
        unsubscribe()
        await runtime.stop()
        raise

    entry.async_on_unload(unsubscribe)

    return True


async def async_unload_entry(
    hass: HomeAssistant,
    entry: SteamConfigEntry,
) -> bool:
    """Unload Steam Open Display."""

    unloaded = await hass.config_entries.async_unload_platforms(
        entry,
        PLATFORMS,
    )

    if unloaded:
        await entry.runtime_data.stop()

    return unloaded



async def async_remove_entry(
    hass: HomeAssistant,
    entry: SteamConfigEntry,
) -> None:
    """Remove persistent artwork owned by a config entry."""

    storage = resolve_storage(
        hass.config.config_dir,
        hass.config.media_dirs,
        entry.entry_id,
    )

    await run_persistent_operation(
        hass.async_add_executor_job,
        storage.clear,
    )
