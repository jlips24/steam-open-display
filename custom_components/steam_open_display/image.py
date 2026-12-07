"""Image entities for Steam Open Display."""

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
)
from homeassistant.util import dt as dt_util

from . import SteamConfigEntry
from .artwork.manager import ArtworkState
from .const import DOMAIN, CONF_STEAM_ID


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SteamConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Steam artwork image entities."""

    if entry.runtime_data.artwork is None:
        return

    async_add_entities([
        SteamArtworkImage(hass, entry),
    ])


class SteamArtworkImage(ImageEntity):
    """The latest composed Steam game artwork."""

    _attr_has_entity_name = True
    _attr_translation_key = "game_artwork"
    _attr_content_type = "image/png"
    _attr_should_poll = False

    def __init__(
        self,
        hass: HomeAssistant,
        entry: SteamConfigEntry,
    ) -> None:
        super().__init__(hass)

        self._runtime = entry.runtime_data
        self._manager = self._runtime.artwork

        assert self._manager is not None

        self._artwork_state = self._manager.state
        self._revision = -1

        steam_id = entry.data[CONF_STEAM_ID]

        self._attr_unique_id = f"{steam_id}_game_artwork"

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, steam_id)},
            name="Steam",
            manufacturer="Valve",
            model="Steam Account",
        )

    @property
    def available(self) -> bool:
        """Whether an image has been generated."""

        return self._artwork_state.png is not None

    @property
    def extra_state_attributes(self):
        """Expose the game and media source represented."""

        return {
            "app_id": self._artwork_state.app_id,
            "media_source": (
                self._runtime.media_source
                if self.available
                else None
            ),
        }

    async def async_image(self) -> bytes | None:
        """Return the latest published PNG directly."""

        return self._artwork_state.png

    async def async_added_to_hass(self) -> None:
        """Subscribe to artwork updates."""

        await super().async_added_to_hass()

        self.async_on_remove(
            self._manager.subscribe(
                self._handle_artwork_update
            )
        )

        self._handle_artwork_update(
            self._manager.state
        )

    @callback
    def _handle_artwork_update(
        self,
        state: ArtworkState,
    ) -> None:
        """Update only when the published artwork changes."""

        self._artwork_state = state

        if state.revision == self._revision:
            return

        self._revision = state.revision

        if state.png is not None:
            self._attr_image_last_updated = dt_util.utcnow()

        self.async_write_ha_state()
