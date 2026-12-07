"""Convert integration options into artwork settings."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from .. import const as C

from .achievements import AchievementSettings
from .composition import LogoPosition, RenderSettings
from .profiles import (
    ColorProfile,
    get_overlay_palette,
    get_palette,
)
from .renderer import DiffusionSettings
from .provider import ArtworkProvider
from .selection import SelectionSettings
from .settings import ArtworkSettings
from .steamgriddb import ArtworkFormat, ContentFilters


ARTWORK_STYLES = (
    "alternate",
    "blurred",
    "no_logo",
    "material",
    "white_logo",
)

LOGO_STYLES = (
    "official",
    "white",
    "black",
    "custom",
)

MAX_OUTPUT_DIMENSION = 4096
MAX_OUTPUT_PIXELS = 8_388_608


@dataclass(frozen=True, slots=True)
class ArtworkConfiguration:
    """Validated artwork configuration."""

    enabled: bool
    api_key: str = field(repr=False)
    color_profile: ColorProfile
    settings: ArtworkSettings


def _boolean(options, key):
    value = options[key]

    if type(value) is not bool:
        raise ValueError(f"Invalid boolean: {key}")

    return value


def _integer(options, key, minimum, maximum):
    value = options[key]

    if (
        type(value) is not int
        or not minimum <= value <= maximum
    ):
        raise ValueError(f"Invalid integer: {key}")

    return value


def _percentage(options, key, minimum=0, maximum=100):
    return (
        _integer(options, key, minimum, maximum)
        / 100
    )


def parse_artwork_options(
    options: Mapping[str, Any],
) -> ArtworkConfiguration:
    """Validate stored options and construct render settings."""

    values = {
        **C.DEFAULT_ARTWORK_OPTIONS,
        **options,
    }

    enabled = _boolean(
        values,
        C.CONF_ARTWORK_ENABLED,
    )

    provider = ArtworkProvider(
        values[C.CONF_ARTWORK_PROVIDER]
    )

    api_key = values[C.CONF_STEAMGRIDDB_API_KEY]

    if not isinstance(api_key, str):
        raise ValueError("Invalid SteamGridDB API key")

    api_key = api_key.strip()

    if (
        enabled
        and provider == ArtworkProvider.STEAMGRIDDB
        and not api_key
    ):
        raise ValueError("SteamGridDB API key required")

    width = _integer(
        values,
        C.CONF_OUTPUT_WIDTH,
        1,
        MAX_OUTPUT_DIMENSION,
    )

    height = _integer(
        values,
        C.CONF_OUTPUT_HEIGHT,
        1,
        MAX_OUTPUT_DIMENSION,
    )

    if width * height > MAX_OUTPUT_PIXELS:
        raise ValueError("Output resolution too large")

    profile = ColorProfile(
        values[C.CONF_COLOR_PROFILE]
    )

    palette = get_palette(profile)

    diffusion_enabled = _boolean(
        values,
        C.CONF_DIFFUSION_ENABLED,
    )

    diffusion_strength = _percentage(
        values,
        C.CONF_DIFFUSION_STRENGTH,
    )

    artwork_styles = values[C.CONF_ARTWORK_STYLES]

    if (
        not isinstance(artwork_styles, (list, tuple))
        or any(
            style not in ARTWORK_STYLES
            for style in artwork_styles
        )
    ):
        raise ValueError("Invalid artwork styles")

    artwork_styles = tuple(
        dict.fromkeys(artwork_styles)
    )

    logo_style = values[C.CONF_LOGO_STYLE]

    if logo_style not in LOGO_STYLES:
        raise ValueError("Invalid logo style")

    selection = SelectionSettings(
        artwork_format=ArtworkFormat(
            values[C.CONF_ARTWORK_FORMAT]
        ),
        artwork_styles=artwork_styles,
        logo_enabled=_boolean(
            values,
            C.CONF_LOGO_ENABLED,
        ),
        logo_style=logo_style,
        filters=ContentFilters(
            allow_nsfw=_boolean(
                values,
                C.CONF_ALLOW_NSFW,
            ),
            allow_humor=_boolean(
                values,
                C.CONF_ALLOW_HUMOR,
            ),
            allow_epilepsy=_boolean(
                values,
                C.CONF_ALLOW_EPILEPSY,
            ),
        ),
    )

    render = RenderSettings(
        width=width,
        height=height,
        logo_position=LogoPosition(
            values[C.CONF_LOGO_POSITION]
        ),
        logo_width=_percentage(
            values,
            C.CONF_LOGO_WIDTH,
            1,
        ),
        logo_shadow=_boolean(
            values,
            C.CONF_LOGO_SHADOW,
        ),
        brightness=_percentage(
            values,
            C.CONF_BRIGHTNESS,
            0,
            300,
        ),
        contrast=_percentage(
            values,
            C.CONF_CONTRAST,
            0,
            300,
        ),
        saturation=_percentage(
            values,
            C.CONF_SATURATION,
            0,
            300,
        ),
    )

    if palette is None:
        diffusion = DiffusionSettings(
            enabled=False,
            strength=diffusion_strength,
        )
    else:
        diffusion = DiffusionSettings(
            enabled=diffusion_enabled,
            strength=diffusion_strength,
            palette=palette,
        )

    achievements = AchievementSettings(
        enabled=_boolean(
            values,
            C.CONF_ACHIEVEMENT_OVERLAY_ENABLED,
        ),
        width=_percentage(
            values,
            C.CONF_ACHIEVEMENT_OVERLAY_WIDTH,
            1,
        ),
        palette=get_overlay_palette(profile),
    )

    return ArtworkConfiguration(
        enabled=enabled,
        api_key=api_key,
        color_profile=profile,
        settings=ArtworkSettings(
            provider=provider,
            selection=selection,
            render=render,
            diffusion=diffusion,
            achievements=achievements,
        ),
    )
