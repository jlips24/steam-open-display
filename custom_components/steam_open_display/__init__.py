"""Steam Open Display integration."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback

from .const import (
    CONF_REFRESH_TOKEN,
    CONF_ACHIEVEMENT_REFRESH_INTERVAL,
    DEFAULT_ACHIEVEMENT_REFRESH_INTERVAL,
)
from .steam.manager import SteamConnectionManager
from .steam.models import ConnectionState, SteamState


type SteamConfigEntry = ConfigEntry[SteamConnectionManager]

PLATFORMS = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SteamConfigEntry,
) -> bool:
    manager = SteamConnectionManager(
        entry.data[CONF_REFRESH_TOKEN],
        refresh_interval=entry.options.get(
            CONF_ACHIEVEMENT_REFRESH_INTERVAL,
            DEFAULT_ACHIEVEMENT_REFRESH_INTERVAL,
        ),
    )

    entry.runtime_data = manager

    @callback
    def handle_state(state: SteamState) -> None:
        if (
            state.connection
            == ConnectionState.AUTHENTICATION_REQUIRED
        ):
            entry.async_start_reauth(hass)

    entry.async_on_unload(
        manager.subscribe(handle_state)
    )

    await hass.config_entries.async_forward_entry_setups(
        entry,
        PLATFORMS,
    )

    manager.start()

    return True


async def async_unload_entry(
    hass: HomeAssistant,
    entry: SteamConfigEntry,
) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(
        entry,
        PLATFORMS,
    )

    if unloaded:
        await entry.runtime_data.stop()

    return unloaded
