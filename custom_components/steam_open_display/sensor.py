"""Sensors for Steam Open Display."""

from homeassistant.components.sensor import (
    SensorEntity,
    SensorDeviceClass,
)
from homeassistant.core import HomeAssistant, callback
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
        SteamMetadataSensor(
            entry,
            "current_game",
            "name",
            "mdi:gamepad-variant",
        ),
        SteamMetadataSensor(
            entry,
            "achievements_unlocked",
            "achievements_unlocked",
            "mdi:trophy",
        ),
        SteamMetadataSensor(
            entry,
            "achievements_total",
            "achievements_total",
            "mdi:trophy-outline",
        ),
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


class SteamMetadataSensor(SteamEntity, SensorEntity):
    """Metadata for the currently running Steam game."""

    def __init__(self, entry, key, field, icon):
        super().__init__(entry, key)
        self._metadata_field = field
        self._attr_icon = icon

    @property
    def native_value(self):
        metadata = self._manager.metadata.state

        if not self._manager.state.available:
            return None

        if metadata.app_id != self._manager.state.app_id:
            return None

        return getattr(metadata, self._metadata_field)

    async def async_added_to_hass(self):
        await super().async_added_to_hass()

        self.async_on_remove(
            self._manager.metadata.subscribe(
                self._handle_metadata_update
            )
        )

        self.async_write_ha_state()

    @callback
    def _handle_metadata_update(self, state):
        self.async_write_ha_state()
