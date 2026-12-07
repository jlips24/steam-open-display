"""Unified artwork rendering pipeline."""

from dataclasses import dataclass

from PIL import Image

from .achievements import (
    AchievementSettings,
    add_achievements,
)
from .composition import (
    CompositionResult,
    RenderSettings,
    add_logo,
    decode_image,
    fit_background,
)
from .diffusion import (
    DEFAULT_DIFFUSION_STRENGTH,
    SEVEN_COLOR_INKS,
    controlled_diffusion,
)


@dataclass(frozen=True, slots=True)
class DiffusionSettings:
    """Optional background-only diffusion settings."""

    enabled: bool = False
    strength: float = DEFAULT_DIFFUSION_STRENGTH
    palette: tuple[tuple[int, int, int], ...] = SEVEN_COLOR_INKS


@dataclass(slots=True)
class RenderedArtwork:
    """Final artwork and overlay placement information."""

    png: bytes
    logo_bounds: tuple[int, int, int, int] | None
    achievement_bounds: tuple[int, int, int, int] | None


def prepare_background(
    background_data: bytes | None,
    settings: RenderSettings,
    diffusion: DiffusionSettings = DiffusionSettings(),
) -> bytes:
    """Prepare a reusable, display-sized background."""

    if background_data is None:
        background = Image.new(
            "RGB",
            (settings.width, settings.height),
            "black",
        )
    else:
        background = fit_background(
            decode_image(background_data),
            settings,
        ).convert("RGB")

    if diffusion.enabled:
        background = controlled_diffusion(
            background,
            diffusion.strength,
            palette=diffusion.palette,
        )

    return CompositionResult(
        image=background,
    ).to_png()


def render_artwork(
    background_data: bytes,
    settings: RenderSettings,
    *,
    logo_data: bytes | None = None,
    unlocked: int | None = None,
    total: int | None = None,
    achievements: AchievementSettings = AchievementSettings(),
) -> RenderedArtwork:
    """Compose overlays without reprocessing the background."""

    background = decode_image(background_data)

    expected_size = (settings.width, settings.height)

    if background.size != expected_size:
        raise ValueError(
            "Prepared background dimensions do not match "
            "render settings"
        )

    logo_bounds = None

    if logo_data is not None:
        logo_bounds = add_logo(
            background,
            decode_image(logo_data),
            settings,
        )

    result = CompositionResult(
        image=background.convert("RGB"),
        logo_bounds=logo_bounds,
    )

    achievement_bounds = None

    if unlocked is not None and total is not None:
        achievement_bounds = add_achievements(
            result,
            unlocked,
            total,
            settings,
            achievements,
        )

    return RenderedArtwork(
        png=result.to_png(),
        logo_bounds=logo_bounds,
        achievement_bounds=achievement_bounds,
    )
