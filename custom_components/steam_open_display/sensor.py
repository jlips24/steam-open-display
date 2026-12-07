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
from homeassistant.helpers.device_registry import DeviceInfo

from .artwork.manager import ArtworkStatus
from .const import DOMAIN, CONF_STEAM_ID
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


    if entry.runtime_data.artwork is not None:
        async_add_entities([
            SteamArtworkStatusSensor(entry),
            SteamArtworkAppIdSensor(entry),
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


class SteamArtworkSensor(SensorEntity):
    """Base sensor for artwork generation."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry, key):
        self._artwork = entry.runtime_data.artwork

        assert self._artwork is not None

        steam_id = entry.data[CONF_STEAM_ID]

        self._attr_unique_id = f"{steam_id}_{key}"
        self._attr_translation_key = key

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, steam_id)},
            name="Steam",
            manufacturer="Valve",
            model="Steam Account",
        )

    async def async_added_to_hass(self):
        await super().async_added_to_hass()

        self.async_on_remove(
            self._artwork.subscribe(
                self._handle_artwork_update
            )
        )

        self.async_write_ha_state()

    @callback
    def _handle_artwork_update(self, state):
        self.async_write_ha_state()


class SteamArtworkStatusSensor(SteamArtworkSensor):
    """Artwork generation status."""

    _attr_icon = "mdi:image-sync"
    _attr_device_class = SensorDeviceClass.ENUM

    _attr_options = [
        status.value for status in ArtworkStatus
    ]

    def __init__(self, entry):
        super().__init__(entry, "artwork_status")

    @property
    def native_value(self):
        return self._artwork.state.status.value


class SteamArtworkAppIdSensor(SteamArtworkSensor):
    """App ID represented by the published artwork."""

    _attr_icon = "mdi:image"

    def __init__(self, entry):
        super().__init__(entry, "artwork_app_id")

    @property
    def native_value(self):
        return self._artwork.state.app_id
