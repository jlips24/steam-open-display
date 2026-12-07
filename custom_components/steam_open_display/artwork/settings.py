"""Artwork settings and deterministic cache identities."""

import hashlib
import json

from dataclasses import asdict, dataclass

from .achievements import AchievementSettings
from .composition import RenderSettings
from .renderer import DiffusionSettings
from .provider import ArtworkProvider
from .selection import SelectionSettings, resolve_format


SELECTION_VERSION = 1
BACKGROUND_VERSION = 1
COMPOSITION_VERSION = 1


def _key(data: dict) -> str:
    """Generate a stable identity for rendering inputs."""

    encoded = json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")

    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class ArtworkSettings:
    """Complete configuration for one artwork output profile."""

    selection: SelectionSettings = SelectionSettings()
    render: RenderSettings = RenderSettings()
    diffusion: DiffusionSettings = DiffusionSettings()
    achievements: AchievementSettings = AchievementSettings()
    provider: ArtworkProvider = ArtworkProvider.STEAMGRIDDB

    def selection_key(self, app_id: int) -> str:
        """Identify the requested artwork selection."""

        if self.provider == ArtworkProvider.STEAM:
            return _key({
                "version": SELECTION_VERSION,
                "provider": self.provider.value,
                "app_id": app_id,
                "logo_enabled": self.selection.logo_enabled,
            })

        # Preserve existing SteamGridDB cache identities.
        selection = asdict(self.selection)

        selection["artwork_format"] = resolve_format(
            self.selection.artwork_format,
            self.render.width,
            self.render.height,
        ).value

        return _key({
            "version": SELECTION_VERSION,
            "app_id": app_id,
            "selection": selection,
        })

    def background_key(
        self,
        selection_key: str,
        background_id: int | None,
    ) -> str:
        """Identify the processed background."""

        render = self.render

        diffusion = (
            asdict(self.diffusion)
            if self.diffusion.enabled
            else {"enabled": False}
        )

        return _key({
            "version": BACKGROUND_VERSION,
            "selection_key": selection_key,
            "background_id": background_id,
            "width": render.width,
            "height": render.height,
            "brightness": render.brightness,
            "contrast": render.contrast,
            "saturation": render.saturation,
            "diffusion": diffusion,
        })

    def composition_key(
        self,
        background_key: str,
        logo_id: int | None,
        unlocked: int | None,
        total: int | None,
    ) -> str:
        """Identify the final composed artwork."""

        render = self.render

        achievements = (
            {
                "settings": asdict(self.achievements),
                "unlocked": unlocked,
                "total": total,
            }
            if self.achievements.enabled
            else {"enabled": False}
        )

        return _key({
            "version": COMPOSITION_VERSION,
            "background_key": background_key,
            "logo_id": logo_id,
            "logo_position": render.logo_position,
            "logo_width": render.logo_width,
            "logo_max_height": render.logo_max_height,
            "logo_shadow": render.logo_shadow,
            "edge_padding": render.edge_padding,
            "achievements": achievements,
        })
