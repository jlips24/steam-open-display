"""Predefined layouts and native display colors."""

import colorsys

from dataclasses import dataclass
from enum import StrEnum

from PIL import Image

from .profiles import ColorProfile, get_palette


class ScreenLayout(StrEnum):
    CLASSIC = "classic"
    INFORMATION = "information"
    LIBRARY = "library"
    ACHIEVEMENTS = "achievements"


class BackgroundAppearance(StrEnum):
    AUTOMATIC = "automatic"
    LIGHT = "light"
    DARK = "dark"


WHITE = (255, 255, 255)
BLACK = (0, 0, 0)


@dataclass(frozen=True, slots=True)
class Region:
    x: int
    y: int
    width: int
    height: int

    @property
    def bounds(self):
        return (
            self.x,
            self.y,
            self.x + self.width,
            self.y + self.height,
        )


@dataclass(frozen=True, slots=True)
class LayoutGeometry:
    artwork: Region | None
    information: Region
    logo: Region | None = None


def geometry(layout, width, height):
    layout = ScreenLayout(layout)

    if min(width, height) < 32:
        raise ValueError("Card dimensions must be at least 32 pixels")

    margin = max(2, round(min(width, height) * 0.035))
    gap = margin
    w = width - margin * 2
    h = height - margin * 2

    if layout == ScreenLayout.ACHIEVEMENTS:
        logo_height = round(h * 0.32)

        return LayoutGeometry(
            artwork=None,
            logo=Region(margin, margin, w, logo_height),
            information=Region(
                margin,
                margin + logo_height + gap,
                w,
                h - logo_height - gap,
            ),
        )

    if layout == ScreenLayout.LIBRARY and width >= height:
        artwork_width = min(
            round(h * 2 / 3),
            round(w * 0.52),
        )

        return LayoutGeometry(
            artwork=Region(
                margin, margin, artwork_width, h
            ),
            information=Region(
                margin + artwork_width + gap,
                margin,
                w - artwork_width - gap,
                h,
            ),
        )

    if layout in (
        ScreenLayout.INFORMATION,
        ScreenLayout.LIBRARY,
    ):
        ratio = (
            460 / 215
            if layout == ScreenLayout.INFORMATION
            else 2 / 3
        )

        artwork_height = min(
            round(w / ratio),
            round(h * 0.64),
        )

        return LayoutGeometry(
            artwork=Region(
                margin, margin, w, artwork_height
            ),
            information=Region(
                margin,
                margin + artwork_height + gap,
                w,
                h - artwork_height - gap,
            ),
        )

    raise ValueError("Classic uses the existing renderer")


def linear_channel(value):
    value /= 255

    if value <= 0.04045:
        return value / 12.92

    return ((value + 0.055) / 1.055) ** 2.4


def luminance(color):
    r, g, b = map(linear_channel, color)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a, b):
    high, low = sorted(
        (luminance(a), luminance(b)),
        reverse=True,
    )
    return (high + 0.05) / (low + 0.05)


def edge_samples(image):
    image = image.convert("RGBA")
    image.thumbnail((96, 96), Image.Resampling.LANCZOS)

    w, h = image.size
    border = max(1, round(min(w, h) * 0.08))
    pixels = image.load()

    return [
        pixels[x, y][:3]
        for y in range(h)
        for x in range(w)
        if (
            x < border
            or y < border
            or x >= w - border
            or y >= h - border
        )
        and pixels[x, y][3] >= 192
    ]


def perceptual_distance(a, b):
    r1, g1, b1 = a
    r2, g2, b2 = b
    mean_r = (r1 + r2) / 2

    return (
        (2 + mean_r / 256) * (r1 - r2) ** 2
        + 4 * (g1 - g2) ** 2
        + (2 + (255 - mean_r) / 256) * (b1 - b2) ** 2
    ) ** 0.5


def visible_samples(image):
    """Sample visible asset pixels without transparent padding."""

    if image is None:
        return []

    image = image.convert("RGBA")

    bounds = image.getchannel("A").getbbox()

    if bounds is None:
        return []

    image = image.crop(bounds)
    image.thumbnail((96, 96), Image.Resampling.LANCZOS)

    return [
        pixel[:3]
        for pixel in image.getdata()
        if pixel[3] >= 192
    ]


def foreground_color(background):
    """Select readable black or white text."""

    return max(
        (BLACK, WHITE),
        key=lambda color: contrast_ratio(color, background),
    )


def dominant_hues(samples):
    histogram = [0.0] * 24

    for color in samples:
        hue, saturation, value = colorsys.rgb_to_hsv(
            *(channel / 255 for channel in color)
        )

        if saturation < 0.18 or value < 0.12:
            continue

        index = min(23, int(hue * 24))
        histogram[index] += saturation

    indices = sorted(
        range(24),
        key=lambda index: histogram[index],
        reverse=True,
    )

    return tuple(
        (index + 0.5) / 24
        for index in indices[:3]
        if histogram[index] > 0
    )


def muted_candidates(samples, appearance):
    """Generate restrained colors across brightness levels."""

    appearance = BackgroundAppearance(appearance)

    light_levels = (0.76, 0.82, 0.88)
    dark_levels = (0.16, 0.20, 0.24, 0.28, 0.30)
    middle_levels = (0.40, 0.50, 0.60)

    if appearance == BackgroundAppearance.LIGHT:
        levels = light_levels
    elif appearance == BackgroundAppearance.DARK:
        levels = dark_levels
    else:
        levels = dark_levels + middle_levels + light_levels

    dominant = dominant_hues(samples)
    hues = set()

    for hue in dominant:
        for offset in (0, 1/12, -1/12, 0.5):
            hues.add(round((hue + offset) % 1, 5))

    if not hues:
        hues = {0.10, 0.30, 0.58, 0.75}

    candidates = []

    for lightness in levels:
        neutral = round(lightness * 255)
        candidates.append((neutral, neutral, neutral))

        for hue in sorted(hues):
            for saturation in (0.18, 0.28, 0.36):
                rgb = colorsys.hls_to_rgb(
                    hue, lightness, saturation
                )

                candidates.append(tuple(
                    round(channel * 255)
                    for channel in rgb
                ))

    return tuple(dict.fromkeys(candidates))


def eligible_backgrounds(
    profile,
    appearance=BackgroundAppearance.DARK,
    samples=(),
):
    profile = ColorProfile(profile)
    appearance = BackgroundAppearance(appearance)

    if profile == ColorProfile.MONOCHROME:
        return (
            (WHITE,)
            if appearance == BackgroundAppearance.LIGHT
            else (BLACK,)
        )

    if profile == ColorProfile.GRAYSCALE:
        if appearance == BackgroundAppearance.LIGHT:
            return ((170, 170, 170), WHITE)

        if appearance == BackgroundAppearance.DARK:
            return (BLACK, (85, 85, 85))

        return (
            BLACK,
            (85, 85, 85),
            (170, 170, 170),
            WHITE,
        )

    return muted_candidates(samples, appearance)


def bounded_samples(samples, maximum=192):
    if len(samples) <= maximum:
        return samples

    return [
        samples[index * len(samples) // maximum]
        for index in range(maximum)
    ]


def circular_distance(a, b):
    difference = abs(a - b)
    return min(difference, 1 - difference)


def harmony_score(color, hues):
    """Reward related and complementary hues."""

    if not hues:
        return 0.7

    hue, saturation, _ = colorsys.rgb_to_hsv(
        *(channel / 255 for channel in color)
    )

    if saturation < 0.06:
        return 0.65

    distance = min(
        min(
            circular_distance(hue, reference),
            circular_distance(
                hue, (reference + 0.5) % 1
            ),
        )
        for reference in hues
    )

    return max(0.0, 1 - distance * 4)


def choose_background(
    profile,
    image=None,
    logo=None,
    appearance=BackgroundAppearance.DARK,
):
    """Return a fixed background color."""
    if profile in (
        ColorProfile.MONOCHROME,
        ColorProfile.GRAYSCALE,
    ):
        return (0, 0, 0)

    return (48, 69, 104)


def accent_color(profile, background=BLACK):
    """Select a contrasting accent using native display inks."""

    profile = ColorProfile(profile)
    foreground = foreground_color(background)

    if profile == ColorProfile.RGB:
        candidates = (
            (38, 91, 128),
            (39, 100, 73),
            (122, 62, 45),
            (243, 198, 78),
            (255, 220, 100),
        )
    else:
        candidates = get_palette(profile) or ()

    eligible = [
        color for color in candidates
        if color not in (BLACK, WHITE)
        and contrast_ratio(color, background) >= 4.5
    ]

    if not eligible:
        return foreground

    return max(
        eligible,
        key=lambda color: contrast_ratio(
            color, background
        ),
    )
