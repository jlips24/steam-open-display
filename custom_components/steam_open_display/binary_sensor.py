"""Binary sensors for Steam Open Display."""

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
)

from . import SteamConfigEntry
from .entity import SteamEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SteamConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([
        SteamGamingSensor(entry),
    ])


class SteamGamingSensor(
    SteamEntity,
    BinarySensorEntity,
):
    """Whether a Steam game is running."""

    _attr_icon = "mdi:controller"

    def __init__(self, entry):
        super().__init__(entry, "gaming")

    @property
    def is_on(self):
        return self._state.is_gaming
