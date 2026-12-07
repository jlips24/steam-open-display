"""Display-independent artwork color profiles."""

from enum import StrEnum

from .achievements import OverlayPalette
from .diffusion import SEVEN_COLOR_INKS


class ColorProfile(StrEnum):
    RGB = "rgb"
    MONOCHROME = "monochrome"
    GRAYSCALE = "grayscale"
    BWR = "bwr"
    BWY = "bwy"
    BWRY = "bwry"
    SPECTRA_6 = "spectra_6"
    ACEP_7 = "acep_7"


BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
RED = (255, 0, 0)
YELLOW = (255, 255, 0)
GREEN = (0, 255, 0)
BLUE = (0, 0, 255)


PALETTES = {
    ColorProfile.RGB: None,
    ColorProfile.MONOCHROME: (
        BLACK,
        WHITE,
    ),
    ColorProfile.GRAYSCALE: (
        BLACK,
        (85, 85, 85),
        (170, 170, 170),
        WHITE,
    ),
    ColorProfile.BWR: (
        BLACK,
        WHITE,
        RED,
    ),
    ColorProfile.BWY: (
        BLACK,
        WHITE,
        YELLOW,
    ),
    ColorProfile.BWRY: (
        BLACK,
        WHITE,
        RED,
        YELLOW,
    ),
    ColorProfile.SPECTRA_6: (
        BLACK,
        WHITE,
        RED,
        YELLOW,
        GREEN,
        BLUE,
    ),
    ColorProfile.ACEP_7: SEVEN_COLOR_INKS,
}


def get_palette(
    profile: ColorProfile,
) -> tuple[tuple[int, int, int], ...] | None:
    """Return the nominal palette for background diffusion."""

    return PALETTES[ColorProfile(profile)]


def supports_diffusion(profile: ColorProfile) -> bool:
    """Return whether controlled diffusion is applicable."""

    return get_palette(profile) is not None


def get_overlay_palette(
    profile: ColorProfile,
) -> OverlayPalette:
    """Choose an appropriate achievement overlay style."""

    profile = ColorProfile(profile)

    if profile == ColorProfile.RGB:
        return OverlayPalette.FULL_COLOR

    if profile in (
        ColorProfile.MONOCHROME,
        ColorProfile.GRAYSCALE,
        ColorProfile.BWR,
    ):
        return OverlayPalette.MONOCHROME

    return OverlayPalette.LIMITED_COLOR
