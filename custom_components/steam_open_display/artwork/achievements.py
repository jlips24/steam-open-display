"""Achievement overlays for Steam Open Display."""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from functools import lru_cache
import math

from PIL import Image, ImageDraw, ImageFont, ImageFilter

from .composition import LogoPosition, get_padding


FONT_PATH = Path(__file__).parent / "fonts/DejaVuSans-Bold.ttf"

GOLD = "#F3C64E"
WHITE = "#FFFFFF"
BLACK = "#000000"
PANEL = "#30343A"
TRACK = "#777B80"

SCALE = 3
BASE_WIDTH = 330
BASE_HEIGHT = 116


class OverlayPalette(StrEnum):
    FULL_COLOR = "full_color"
    LIMITED_COLOR = "limited_color"
    MONOCHROME = "monochrome"


@dataclass(frozen=True, slots=True)
class AchievementSettings:
    enabled: bool = True
    width: float = 0.55
    palette: OverlayPalette = OverlayPalette.FULL_COLOR
    shadow: bool | None = None


@dataclass(frozen=True, slots=True)
class AchievementProgress:
    unlocked: int
    total: int

    @property
    def valid(self):
        return self.total > 0 and 0 <= self.unlocked <= self.total

    @property
    def perfect(self):
        return self.valid and self.unlocked == self.total

    @property
    def percentage(self):
        if not self.valid:
            return 0
        return self.unlocked * 100 // self.total


@lru_cache(maxsize=32)
def font(size):
    return ImageFont.truetype(str(FONT_PATH), size)


def outlined_composite(canvas, layer, thickness=2.0):
    """Outline the combined silhouette, not its primitives."""

    radius = max(1, round(thickness * SCALE))

    alpha = layer.getchannel("A")
    expanded = alpha.filter(
        ImageFilter.MaxFilter(radius * 2 + 1)
    )

    outline = Image.new("RGBA", layer.size, BLACK)
    outline.putalpha(expanded)

    canvas.alpha_composite(outline)
    canvas.alpha_composite(layer)


def draw_text(canvas, text, x, y, size, color,
              max_width=None):
    layer = Image.new("RGBA", canvas.size)
    draw = ImageDraw.Draw(layer)

    size = round(size * SCALE)
    face = font(size)

    if max_width is not None:
        while (
            face.getlength(text) > max_width * SCALE
            and size > 1
        ):
            size -= 1
            face = font(size)

    draw.text(
        (round(x * SCALE), round(y * SCALE)),
        text,
        font=face,
        fill=color,
        anchor="mm",
    )

    outlined_composite(canvas, layer, 1.8)


def draw_trophy(canvas, x, y, size, color,
                perfect=False):
    """Draw a unified trophy silhouette."""

    layer = Image.new("RGBA", canvas.size)
    draw = ImageDraw.Draw(layer)

    unit = size / 64

    def point(px, py):
        return (
            round((x + px * unit) * SCALE),
            round((y + py * unit) * SCALE),
        )

    def box(x1, y1, x2, y2):
        return (*point(x1, y1), *point(x2, y2))

    # Handles: rings with transparent openings.
    for left in (3, 41):
        draw.rounded_rectangle(
            box(left, 8, left + 20, 34),
            radius=round(9 * unit * SCALE),
            fill=color,
        )

        draw.rounded_rectangle(
            box(left + 5, 13, left + 15, 28),
            radius=round(4 * unit * SCALE),
            fill=(0, 0, 0, 0),
        )

    # Cup, stem and pedestal are merged before outlining.
    draw.rounded_rectangle(
        box(15, 3, 49, 31),
        radius=round(3 * unit * SCALE),
        fill=color,
    )

    draw.ellipse(
        box(15, 14, 49, 43),
        fill=color,
    )

    draw.rectangle(
        box(28, 35, 36, 52),
        fill=color,
    )

    draw.rounded_rectangle(
        box(21, 49, 43, 55),
        radius=round(2 * unit * SCALE),
        fill=color,
    )

    draw.rounded_rectangle(
        box(15, 55, 49, 61),
        radius=round(2 * unit * SCALE),
        fill=color,
    )

    if perfect:
        # Separate curved branches surrounding the trophy.
        for side in (-1, 1):
            def branch_position(t):
                return (
                    32 + side * (
                        13 + 31 * math.sin(t * math.pi / 2)
                    ),
                    73 - 66 * t,
                )

            branch = [
                point(*branch_position(i / 48))
                for i in range(49)
            ]

            draw.line(
                branch,
                fill=color,
                width=max(1, round(2.2 * unit * SCALE)),
                joint="curve",
            )

            # Smooth, tapered almond-shaped leaves.
            for i in range(5):
                t = 0.18 + i * 0.17
                px, py = branch_position(t)

                for direction in (-1, 1):
                    angle = math.radians(
                        -90 + side * direction * 48
                    )

                    length = 12
                    half_width = 3.1

                    ux = math.cos(angle)
                    uy = math.sin(angle)
                    vx = -uy
                    vy = ux

                    leaf = []

                    for edge in (1, -1):
                        steps = (
                            range(17)
                            if edge == 1
                            else range(16, -1, -1)
                        )

                        for j in steps:
                            s = j / 16
                            spread = (
                                half_width
                                * math.sin(math.pi * s)
                                * edge
                            )

                            leaf.append(point(
                                px + ux * length * s + vx * spread,
                                py + uy * length * s + vy * spread,
                            ))

                    draw.polygon(leaf, fill=color)

    outlined_composite(canvas, layer)


def render_panel(
    progress,
    width=330,
    palette=OverlayPalette.FULL_COLOR,
    shadow=None,
):
    """Render a complete, outlined achievement panel."""

    if not progress.valid:
        return None

    palette = OverlayPalette(palette)

    if shadow is None:
        shadow = palette == OverlayPalette.FULL_COLOR
    monochrome = palette == OverlayPalette.MONOCHROME

    accent, background, track = {
        OverlayPalette.FULL_COLOR: (
            GOLD, PANEL, TRACK
        ),
        OverlayPalette.LIMITED_COLOR: (
            "#FFFF00", BLACK, WHITE
        ),
        OverlayPalette.MONOCHROME: (
            WHITE, BLACK, BLACK
        ),
    }[palette]

    canvas = Image.new(
        "RGBA",
        (BASE_WIDTH * SCALE, BASE_HEIGHT * SCALE),
    )

    draw = ImageDraw.Draw(canvas)

    def box(x1, y1, x2, y2):
        return tuple(
            round(v * SCALE)
            for v in (x1, y1, x2, y2)
        )

    count = f"{progress.unlocked} / {progress.total}"

    if progress.perfect:
        draw_trophy(
            canvas, 30, 28, 49,
            accent, perfect=True,
        )

        draw_text(
            canvas, "PERFECT GAME",
            211, 36, 23, accent,
            max_width=204,
        )

        draw_text(
            canvas, count,
            211, 79, 34, WHITE,
            max_width=204,
        )

    else:
        draw_trophy(
            canvas, 18, 15, 46,
            accent,
        )

        draw_text(
            canvas, count,
            149, 37, 34, WHITE,
            max_width=158,
        )

        draw_text(
            canvas, f"{progress.percentage}%",
            274, 37, 25, accent,
            max_width=65,
        )

        # Transparent progress track with a unified exterior outline.
        bar = Image.new("RGBA", canvas.size)
        bar_draw = ImageDraw.Draw(bar)

        bar_bounds = box(20, 79, 310, 96)
        radius = round(8.5 * SCALE)

        # Mask defines the complete rounded bar silhouette.
        mask = Image.new("L", canvas.size)
        ImageDraw.Draw(mask).rounded_rectangle(
            bar_bounds,
            radius=radius,
            fill=255,
        )

        fill_width = min(
            round(
                290 * progress.unlocked
                / progress.total * SCALE
            ),
            (290 - 4) * SCALE,
        )

        if fill_width > 0:
            from PIL import ImageChops

            fill_mask = Image.new("L", canvas.size)

            ImageDraw.Draw(fill_mask).rectangle(
                (
                    20 * SCALE,
                    79 * SCALE,
                    20 * SCALE + fill_width - 1,
                    96 * SCALE,
                ),
                fill=255,
            )

            fill = Image.new("RGBA", canvas.size, accent)
            fill.putalpha(
                ImageChops.multiply(mask, fill_mask)
            )

            bar.alpha_composite(fill)

        # Draw only the exterior outline, leaving the
        # unfilled interior completely transparent.
        outer = mask.filter(
            ImageFilter.MaxFilter(4 * SCALE + 1)
        )

        from PIL import ImageChops

        outline = Image.new("RGBA", canvas.size, BLACK)
        outline.putalpha(
            ImageChops.subtract(outer, mask)
        )

        canvas.alpha_composite(outline)

        # Thin white rim around the entire progress track.
        bar_draw.rounded_rectangle(
            bar_bounds,
            radius=radius,
            outline=WHITE,
            width=round(1.5 * SCALE),
        )

        canvas.alpha_composite(bar)


    if shadow:
        mask = Image.new("L", canvas.size, 0)

        mask.paste(
            canvas.getchannel("A"),
            (0, 2 * SCALE),
        )

        mask = mask.filter(
            ImageFilter.GaussianBlur(3 * SCALE)
        )

        mask = mask.point(lambda p: round(p * 0.85))

        shadow_layer = Image.new(
            "RGBA", canvas.size, BLACK
        )
        shadow_layer.putalpha(mask)
        shadow_layer.alpha_composite(canvas)

        canvas = shadow_layer

    height = max(1, round(
        width * BASE_HEIGHT / BASE_WIDTH
    ))

    return canvas.resize(
        (width, height),
        Image.Resampling.LANCZOS,
    )


OPPOSITE_POSITION = {
    LogoPosition.TOP_LEFT: LogoPosition.BOTTOM_RIGHT,
    LogoPosition.TOP_CENTER: LogoPosition.BOTTOM_CENTER,
    LogoPosition.TOP_RIGHT: LogoPosition.BOTTOM_LEFT,
    LogoPosition.CENTER: LogoPosition.BOTTOM_CENTER,
    LogoPosition.BOTTOM_LEFT: LogoPosition.TOP_RIGHT,
    LogoPosition.BOTTOM_CENTER: LogoPosition.TOP_CENTER,
    LogoPosition.BOTTOM_RIGHT: LogoPosition.TOP_LEFT,
}


def overlaps(a, b, gap=0):
    if a is None or b is None:
        return False

    return not (
        a[2] + gap <= b[0]
        or b[2] + gap <= a[0]
        or a[3] + gap <= b[1]
        or b[3] + gap <= a[1]
    )


def panel_coordinates(position, size, settings):
    w, h = size
    padding = get_padding(settings)

    left = padding
    right = settings.width - w - padding
    center = (settings.width - w) // 2

    top = padding
    bottom = settings.height - h - padding

    return {
        LogoPosition.TOP_LEFT: (left, top),
        LogoPosition.TOP_CENTER: (center, top),
        LogoPosition.TOP_RIGHT: (right, top),
        LogoPosition.CENTER: (
            center, (settings.height - h) // 2
        ),
        LogoPosition.BOTTOM_LEFT: (left, bottom),
        LogoPosition.BOTTOM_CENTER: (center, bottom),
        LogoPosition.BOTTOM_RIGHT: (right, bottom),
    }[position]


def add_achievements(
    composition,
    unlocked,
    total,
    render_settings,
    settings=AchievementSettings(),
):
    """Add achievement progress without obscuring the logo."""

    if not settings.enabled:
        return None

    if unlocked is None or total is None:
        return None

    progress = AchievementProgress(unlocked, total)

    if not progress.valid:
        return None

    preferred = (
        OPPOSITE_POSITION[
            LogoPosition(render_settings.logo_position)
        ]
        if composition.logo_bounds is not None
        else LogoPosition.BOTTOM_CENTER
    )

    positions = (
        preferred,
        *(
            p for p in LogoPosition
            if p != preferred and p != LogoPosition.CENTER
        ),
    )

    padding = get_padding(render_settings)

    width = min(
        round(render_settings.width * settings.width),
        render_settings.width - 2 * padding,
    )

    # Try alternate positions before reducing the panel.
    for factor in (1.0, 0.9, 0.8, 0.7, 0.6):
        panel = render_panel(
            progress,
            width=max(1, round(width * factor)),
            palette=settings.palette,
            shadow=settings.shadow,
        )

        for position in positions:
            x, y = panel_coordinates(
                position,
                panel.size,
                render_settings,
            )

            bounds = (
                x, y,
                x + panel.width,
                y + panel.height,
            )

            if (
                x < padding
                or y < padding
                or bounds[2] > render_settings.width - padding
                or bounds[3] > render_settings.height - padding
            ):
                continue

            if overlaps(
                bounds,
                composition.logo_bounds,
                gap=max(2, padding // 2),
            ):
                continue

            image = composition.image.convert("RGBA")
            image.alpha_composite(panel, (x, y))
            composition.image = image.convert("RGB")

            return bounds

    return None
