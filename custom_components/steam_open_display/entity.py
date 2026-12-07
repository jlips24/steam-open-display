"""Base entity for Steam Open Display."""

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from . import SteamConfigEntry
from .const import DOMAIN, CONF_STEAM_ID
from .steam.models import SteamState


class SteamEntity(Entity):
    """Base Steam entity."""

    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(
        self,
        entry: SteamConfigEntry,
        key: str,
    ) -> None:
        self._manager = entry.runtime_data.steam
        self._state = self._manager.state

        steam_id = entry.data[CONF_STEAM_ID]

        self._attr_unique_id = f"{steam_id}_{key}"
        self._attr_translation_key = key

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, steam_id)},
            name="Steam",
            manufacturer="Valve",
            model="Steam Account",
        )

    @property
    def available(self) -> bool:
        return self._state.available

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        self.async_on_remove(
            self._manager.subscribe(
                self._handle_state
            )
        )

        self._handle_state(self._manager.state)

    @callback
    def _handle_state(self, state: SteamState) -> None:
        self._state = state
        self.async_write_ha_state()
