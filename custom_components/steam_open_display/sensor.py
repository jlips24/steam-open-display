"""Sensors for Steam Open Display."""

from homeassistant.components.sensor import (
    SensorEntity,
    SensorDeviceClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
)

from . import SteamConfigEntry
from .entity import SteamEntity
from .steam.models import ConnectionState


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SteamConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([
        SteamAppIdSensor(entry),
        SteamConnectionSensor(entry),
    ])


class SteamAppIdSensor(SteamEntity, SensorEntity):
    """Current Steam application ID."""

    _attr_icon = "mdi:steam"

    def __init__(self, entry):
        super().__init__(entry, "app_id")

    @property
    def native_value(self):
        return self._state.app_id


class SteamConnectionSensor(SteamEntity, SensorEntity):
    """Steam connection status."""

    _attr_icon = "mdi:connection"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [
        state.value for state in ConnectionState
    ]

    def __init__(self, entry):
        super().__init__(entry, "connection")

    @property
    def available(self):
        return True

    @property
    def native_value(self):
        return self._state.connection.value
