"""Artwork settings and deterministic cache identities."""

import hashlib
import json

from dataclasses import asdict, dataclass

from .achievements import AchievementSettings
from .composition import RenderSettings
from .layouts import ScreenLayout
from .profiles import ColorProfile
from .provider import ArtworkProvider
from .renderer import DiffusionSettings
from .selection import SelectionSettings, resolve_format


SELECTION_VERSION = 2
BACKGROUND_VERSION = 3
COMPOSITION_VERSION = 2


def _key(data):
    encoded = json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")

    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class ArtworkSettings:
    selection: SelectionSettings = SelectionSettings()
    render: RenderSettings = RenderSettings()
    diffusion: DiffusionSettings = DiffusionSettings()
    achievements: AchievementSettings = AchievementSettings()
    provider: ArtworkProvider = ArtworkProvider.STEAMGRIDDB
    logo_provider: ArtworkProvider | None = None
    layout: ScreenLayout = ScreenLayout.CLASSIC
    color_profile: ColorProfile = ColorProfile.RGB
    fallback_available: bool = False

    @property
    def effective_logo_provider(self):
        return self.logo_provider or self.provider

    @property
    def uses_artwork(self):
        return self.layout != ScreenLayout.ACHIEVEMENTS

    @property
    def uses_logo(self):
        return (
            self.layout == ScreenLayout.ACHIEVEMENTS
            or (
                self.layout == ScreenLayout.CLASSIC
                and self.selection.logo_enabled
            )
        )

    @property
    def effective_achievements(self):
        from dataclasses import replace

        if self.layout == ScreenLayout.ACHIEVEMENTS:
            return replace(self.achievements, enabled=True)

        return self.achievements

    def selection_key(self, app_id):
        data = {
            "version": SELECTION_VERSION,
            "app_id": app_id,
            "layout": self.layout,
        }

        if not self.uses_artwork:
            return _key(data)

        data["provider"] = self.provider

        if self.provider == ArtworkProvider.STEAM:
            data["fallback"] = self.fallback_available

        if (
            self.provider == ArtworkProvider.STEAMGRIDDB
            or self.fallback_available
        ):
            styles = self.selection.artwork_styles

            if self.layout != ScreenLayout.CLASSIC:
                styles = tuple(
                    style for style in styles
                    if style != "no_logo"
                )

            data.update(
                styles=styles,
                filters=asdict(self.selection.filters),
            )

            if self.layout == ScreenLayout.CLASSIC:
                data["format"] = resolve_format(
                    self.selection.artwork_format,
                    self.render.width,
                    self.render.height,
                ).value

        return _key(data)

    def logo_selection_key(self, app_id):
        data = {
            "version": SELECTION_VERSION,
            "app_id": app_id,
            "enabled": self.uses_logo,
        }

        if self.uses_logo:
            provider = self.effective_logo_provider
            data["provider"] = provider

            if provider == ArtworkProvider.STEAM:
                data["fallback"] = self.fallback_available

            if (
                provider == ArtworkProvider.STEAMGRIDDB
                or self.fallback_available
            ):
                data.update(
                    style=self.selection.logo_style,
                    filters=asdict(self.selection.filters),
                )

        return _key(data)

    def background_key(
        self,
        selection_key,
        background_id,
        *,
        background_provider=None,
        logo_id=None,
        logo_provider=None,
    ):
        render = self.render

        data = {
            "version": BACKGROUND_VERSION,
            "selection_key": selection_key,
            "background_id": background_id,
            "background_provider": background_provider,
            "layout": self.layout,
            "width": render.width,
            "height": render.height,
            "color_profile": self.color_profile,
        }

        if self.uses_artwork:
            data.update(
                brightness=render.brightness,
                contrast=render.contrast,
                saturation=render.saturation,
                diffusion=(
                    asdict(self.diffusion)
                    if self.diffusion.enabled
                    else {"enabled": False}
                ),
            )

        if self.layout == ScreenLayout.ACHIEVEMENTS:
            data.update(
                logo_id=logo_id,
                logo_provider=logo_provider,
            )

        return _key(data)

    def composition_key(
        self,
        background_key,
        logo_id,
        unlocked,
        total,
        *,
        logo_provider=None,
        game_name=None,
    ):
        data = {
            "version": COMPOSITION_VERSION,
            "background_key": background_key,
            "logo_id": logo_id,
            "logo_provider": logo_provider,
            "layout": self.layout,
        }

        if self.layout == ScreenLayout.CLASSIC:
            data.update(
                logo_position=self.render.logo_position,
                logo_width=self.render.logo_width,
                logo_max_height=self.render.logo_max_height,
                logo_shadow=self.render.logo_shadow,
                edge_padding=self.render.edge_padding,
            )
        else:
            data["game_name"] = game_name

        achievements = self.effective_achievements

        if achievements.enabled:
            data.update(
                achievements=asdict(achievements),
                unlocked=unlocked,
                total=total,
            )
        else:
            data["achievements"] = {"enabled": False}

        return _key(data)
