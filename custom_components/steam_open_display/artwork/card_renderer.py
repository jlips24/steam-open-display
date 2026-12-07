"""Render predefined cards without processing their overlays."""

from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageEnhance, ImageOps

from .achievements import (
    AchievementProgress,
    AchievementSettings,
    font,
)
from .composition import (
    CompositionResult,
    RenderSettings,
    decode_image,
)
from .diffusion import controlled_diffusion
from .layouts import (
    BackgroundAppearance,
    Region,
    ScreenLayout,
    WHITE,
    accent_color,
    choose_background,
    geometry,
    foreground_color,
)
from .profiles import ColorProfile
from .renderer import DiffusionSettings, RenderedArtwork


RESAMPLE = Image.Resampling.LANCZOS


@dataclass(frozen=True, slots=True)
class PreparedCard:
    png: bytes
    background_color: tuple[int, int, int]
    artwork_bounds: tuple[int, int, int, int] | None


def contain(image, region):
    return ImageOps.contain(
        image,
        (region.width, region.height),
        method=RESAMPLE,
    )


def paste_center(canvas, image, region):
    x = region.x + (region.width - image.width) // 2
    y = region.y + (region.height - image.height) // 2

    if image.mode == "RGBA":
        canvas.alpha_composite(image, (x, y))
    else:
        canvas.paste(image, (x, y))

    return (x, y, x + image.width, y + image.height)


def adjust_artwork(image, settings):
    for enhancer, strength in (
        (ImageEnhance.Brightness, settings.brightness),
        (ImageEnhance.Contrast, settings.contrast),
        (ImageEnhance.Color, settings.saturation),
    ):
        if strength != 1:
            image = enhancer(image).enhance(strength)

    return image


def prepare_card(
    artwork_data,
    settings: RenderSettings,
    layout: ScreenLayout,
    profile: ColorProfile,
    diffusion: DiffusionSettings = DiffusionSettings(),
    *,
    logo_data=None,
):
    layout = ScreenLayout(layout)
    regions = geometry(layout, settings.width, settings.height)

    artwork = (
        decode_image(artwork_data)
        if artwork_data is not None
        else None
    )

    logo = (
        decode_image(logo_data)
        if logo_data is not None
        else None
    )

    color = choose_background(
        profile,
        artwork,
        logo,
        BackgroundAppearance.DARK,
    )

    canvas = Image.new(
        "RGBA",
        (settings.width, settings.height),
        (*color, 255),
    )

    bounds = None

    # Only the capsule receives image adjustments or diffusion.
    if artwork is not None and regions.artwork is not None:
        image = contain(artwork, regions.artwork)

        flattened = Image.new("RGB", image.size, color)
        flattened.paste(image, mask=image.getchannel("A"))

        image = adjust_artwork(flattened, settings)

        if diffusion.enabled:
            image = controlled_diffusion(
                image,
                diffusion.strength,
                palette=diffusion.palette,
            )

        bounds = paste_center(canvas, image, regions.artwork)

    return PreparedCard(
        png=CompositionResult(canvas.convert("RGB")).to_png(),
        background_color=color,
        artwork_bounds=bounds,
    )


def band(region, start, end):
    top = round(region.height * start)
    bottom = round(region.height * end)

    return Region(
        region.x,
        region.y + top,
        region.width,
        max(1, bottom - top),
    )


def fitted_text(draw, text, region, size, color=WHITE):
    text = str(text)
    size = max(1, int(size))

    while size > 1:
        face = font(size)
        bounds = draw.textbbox((0, 0), text, font=face)

        if (
            bounds[2] - bounds[0] <= region.width
            and bounds[3] - bounds[1] <= region.height
        ):
            break

        size -= 1

    draw.text(
        (
            region.x + region.width // 2,
            region.y + region.height // 2,
        ),
        text,
        font=font(size),
        fill=color,
        anchor="mm",
    )


def wrapped_lines(text, face, max_width):
    lines = []
    current = ""

    for word in text.split():
        candidate = f"{current} {word}".strip()

        if current and face.getlength(candidate) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate

    if current:
        lines.append(current)

    return lines


def draw_title(draw, title, region):
    size = max(
        1,
        min(
            round(region.width * 0.12),
            round(region.height * 0.65),
        ),
    )

    while size > 1:
        face = font(size)
        lines = wrapped_lines(title, face, region.width)
        line_height = max(1, round(size * 1.2))

        if (
            len(lines) <= 3
            and len(lines) * line_height <= region.height
            and all(
                face.getlength(line) <= region.width
                for line in lines
            )
        ):
            break

        size -= 1

    face = font(size)
    lines = wrapped_lines(title, face, region.width)
    line_height = max(1, round(size * 1.2))

    y = (
        region.y
        + (region.height - len(lines) * line_height) // 2
        + line_height // 2
    )

    for line in lines:
        draw.text(
            (region.x + region.width // 2, y),
            line,
            font=face,
            fill=WHITE,
            anchor="mm",
        )
        y += line_height


def progress_bar(draw, progress, region, accent):
    if region.width < 4 or region.height < 4:
        return

    draw.rectangle(
        (
            region.x,
            region.y,
            region.x + region.width - 1,
            region.y + region.height - 1,
        ),
        outline=WHITE,
        width=1,
    )

    fill = round(
        (region.width - 2)
        * progress.unlocked / progress.total
    )

    if fill > 0:
        draw.rectangle(
            (
                region.x + 1,
                region.y + 1,
                region.x + fill,
                region.y + region.height - 2,
            ),
            fill=accent,
        )


def progress_ring(draw, progress, region, accent):
    size = min(region.width, region.height)
    x = region.x + (region.width - size) // 2
    y = region.y + (region.height - size) // 2

    stroke = max(1, round(size * 0.07))
    inset = stroke

    bounds = (
        x + inset,
        y + inset,
        x + size - inset - 1,
        y + size - inset - 1,
    )

    if size >= 8:
        draw.ellipse(bounds, outline=WHITE, width=1)

        if progress.unlocked:
            draw.arc(
                bounds,
                start=-90,
                end=-90 + 360 * (
                    progress.unlocked / progress.total
                ),
                fill=accent,
                width=stroke,
            )

    fitted_text(
        draw,
        f"{progress.percentage}%",
        Region(
            x + inset * 2,
            y + size // 3,
            max(1, size - inset * 4),
            max(1, size // 3),
        ),
        size * 0.24,
    )


def draw_trophy(draw, region, color):
    """Draw a trophy directly using a native display color."""

    size = min(region.width, region.height)
    x = region.x + (region.width - size) // 2
    y = region.y + (region.height - size) // 2

    def box(a, b, c, d):
        return (
            x + round(a * size),
            y + round(b * size),
            x + round(c * size),
            y + round(d * size),
        )

    stroke = max(1, round(size * 0.06))

    draw.ellipse(
        box(0.05, 0.10, 0.43, 0.55),
        outline=color,
        width=stroke,
    )

    draw.ellipse(
        box(0.57, 0.10, 0.95, 0.55),
        outline=color,
        width=stroke,
    )

    draw.rounded_rectangle(
        box(0.25, 0.04, 0.75, 0.62),
        radius=max(1, round(size * 0.12)),
        fill=color,
    )

    draw.rectangle(
        box(0.45, 0.56, 0.55, 0.82),
        fill=color,
    )

    draw.rounded_rectangle(
        box(0.23, 0.80, 0.77, 0.94),
        radius=max(1, round(size * 0.03)),
        fill=color,
    )


def achievement_message(unlocked, total):
    if total == 0:
        return "No achievements"

    return "Achievements unavailable"


def draw_information(
    draw, region, title, progress, accent,
    layout, enabled, unavailable,
):
    if not enabled:
        draw_title(draw, title, region)
        return None

    if layout == ScreenLayout.INFORMATION:
        ring_size = (
            min(region.height, round(region.width * 0.27))
            if progress is not None
            else 0
        )

        text_width = region.width - ring_size

        if ring_size:
            text_width -= 4

        text_region = Region(
            region.x,
            region.y,
            text_width,
            region.height,
        )

        draw_title(
            draw, title, band(text_region, 0, 0.55)
        )

        label = unavailable

        if progress is not None:
            label = (
                f"{progress.unlocked} / {progress.total}"
                if progress.perfect
                else f"{progress.unlocked} / "
                     f"{progress.total} achievements"
            )

            progress_ring(
                draw,
                progress,
                Region(
                    region.x + region.width - ring_size,
                    region.y,
                    ring_size,
                    region.height,
                ),
                accent,
            )

        fitted_text(
            draw,
            label,
            band(text_region, 0.55, 0.80),
            min(28, region.height * 0.20),
        )

        if progress and progress.perfect:
            fitted_text(
                draw,
                "PERFECT GAME",
                band(text_region, 0.80, 1),
                region.height * 0.15,
                accent,
            )

        return region.bounds

    fitted_text(
        draw,
        "NOW PLAYING",
        band(region, 0.04, 0.15),
        region.width * 0.065,
    )

    draw_title(
        draw, title, band(region, 0.16, 0.44)
    )

    if progress is None:
        fitted_text(
            draw,
            unavailable,
            band(region, 0.52, 0.83),
            region.width * 0.08,
        )
        return region.bounds

    fitted_text(
        draw,
        f"{progress.unlocked} / {progress.total}",
        band(region, 0.48, 0.67),
        region.width * 0.20,
        accent,
    )

    fitted_text(
        draw,
        "PERFECT GAME" if progress.perfect else "ACHIEVEMENTS",
        band(region, 0.68, 0.77),
        region.width * 0.07,
    )

    progress_bar(
        draw, progress, band(region, 0.81, 0.85), accent
    )

    fitted_text(
        draw,
        f"{progress.percentage}% COMPLETE",
        band(region, 0.88, 0.98),
        region.width * 0.07,
    )

    return region.bounds


class ForegroundDraw:
    """Apply the selected foreground only to generated graphics."""

    def __init__(self, canvas, foreground):
        self._draw = ImageDraw.Draw(canvas)
        self._foreground = foreground

    def __getattr__(self, name):
        method = getattr(self._draw, name)

        if name not in (
            "text", "rectangle", "rounded_rectangle",
            "ellipse", "arc", "line", "polygon",
        ):
            return method

        def draw(*args, **kwargs):
            for key in ("fill", "outline"):
                if kwargs.get(key) == WHITE:
                    kwargs[key] = self._foreground

            return method(*args, **kwargs)

        return draw


def render_card(
    background_data,
    settings: RenderSettings,
    layout: ScreenLayout,
    profile: ColorProfile,
    *,
    game_name=None,
    logo_data=None,
    unlocked=None,
    total=None,
    achievements: AchievementSettings = AchievementSettings(),
):
    layout = ScreenLayout(layout)
    regions = geometry(layout, settings.width, settings.height)

    canvas = decode_image(background_data)

    if canvas.size != (settings.width, settings.height):
        raise ValueError("Prepared card dimensions do not match")

    title = game_name or "Unknown game"
    background = canvas.getpixel((0, 0))[:3]
    foreground = foreground_color(background)
    accent = accent_color(profile, background)
    progress = None

    if unlocked is not None and total is not None:
        candidate = AchievementProgress(unlocked, total)

        if candidate.valid:
            progress = candidate

    unavailable = achievement_message(unlocked, total)

    logo_bounds = None
    achievement_bounds = None

    if layout == ScreenLayout.ACHIEVEMENTS:
        logo = (
            decode_image(logo_data)
            if logo_data is not None
            else None
        )

        # Preserve original logo colors and transparency.
        # Only resize and position the asset.
        if logo is not None:
            bounds = logo.getchannel("A").getbbox()

            if bounds:
                logo = contain(logo.crop(bounds), regions.logo)
                logo_bounds = paste_center(
                    canvas, logo, regions.logo
                )

        draw = ForegroundDraw(canvas, foreground)

        if logo_bounds is None:
            draw_title(draw, title, regions.logo)

        region = regions.information

        if progress is None:
            fitted_text(
                draw,
                unavailable,
                region,
                region.width * 0.07,
            )
        else:
            draw_trophy(
                draw,
                band(region, 0.02, 0.33),
                accent,
            )

            fitted_text(
                draw,
                f"{progress.unlocked} / {progress.total}",
                band(region, 0.35, 0.60),
                region.height * 0.23,
            )

            fitted_text(
                draw,
                "PERFECT GAME"
                if progress.perfect
                else "ACHIEVEMENTS",
                band(region, 0.61, 0.75),
                region.height * 0.10,
                accent,
            )

            if not progress.perfect:
                progress_bar(
                    draw,
                    progress,
                    band(region, 0.80, 0.85),
                    accent,
                )

            fitted_text(
                draw,
                f"{progress.percentage}% COMPLETE",
                band(region, 0.88, 0.98),
                region.height * 0.10,
            )

            achievement_bounds = region.bounds

    else:
        achievement_bounds = draw_information(
            ForegroundDraw(canvas, foreground),
            regions.information,
            title,
            progress,
            accent,
            layout,
            achievements.enabled,
            unavailable,
        )

    return RenderedArtwork(
        png=CompositionResult(canvas.convert("RGB")).to_png(),
        logo_bounds=logo_bounds,
        achievement_bounds=achievement_bounds,
    )
