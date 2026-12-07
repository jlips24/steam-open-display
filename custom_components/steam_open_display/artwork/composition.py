"""Display-independent artwork composition."""

import io
from dataclasses import dataclass
from enum import StrEnum

from PIL import (
    Image,
    ImageOps,
    ImageEnhance,
    ImageFilter,
)


MAX_IMAGE_PIXELS = 40_000_000
RESAMPLE = Image.Resampling.LANCZOS


class LogoPosition(StrEnum):
    TOP_LEFT = "top_left"
    TOP_CENTER = "top_center"
    TOP_RIGHT = "top_right"
    CENTER = "center"
    BOTTOM_LEFT = "bottom_left"
    BOTTOM_CENTER = "bottom_center"
    BOTTOM_RIGHT = "bottom_right"


@dataclass(frozen=True, slots=True)
class RenderSettings:
    width: int = 600
    height: int = 448

    logo_position: LogoPosition = LogoPosition.TOP_CENTER
    logo_width: float = 0.65
    logo_max_height: float = 0.40
    edge_padding: float = 0.035
    logo_shadow: bool = True

    brightness: float = 1.0
    contrast: float = 1.0
    saturation: float = 1.0

    def __post_init__(self):
        if self.width <= 0 or self.height <= 0:
            raise ValueError("Invalid display dimensions")

        if self.width * self.height > MAX_IMAGE_PIXELS:
            raise ValueError("Display dimensions too large")

        if not 0 < self.logo_width <= 1:
            raise ValueError("Invalid logo width")

        if not 0 < self.logo_max_height <= 1:
            raise ValueError("Invalid logo height")

        if not 0 <= self.edge_padding < 0.5:
            raise ValueError("Invalid edge padding")

        for value in (
            self.brightness,
            self.contrast,
            self.saturation,
        ):
            if not 0 <= value <= 3:
                raise ValueError("Invalid image adjustment")


@dataclass(slots=True)
class CompositionResult:
    image: Image.Image
    logo_bounds: tuple[int, int, int, int] | None = None

    def to_png(self):
        buffer = io.BytesIO()
        self.image.save(buffer, format="PNG")
        return buffer.getvalue()


def decode_image(data):
    """Decode a static image with a pixel count limit."""

    with Image.open(io.BytesIO(data)) as source:
        if source.width * source.height > MAX_IMAGE_PIXELS:
            raise ValueError("Image exceeds pixel limit")

        if getattr(source, "is_animated", False):
            raise ValueError("Animated images are unsupported")

        return ImageOps.exif_transpose(source).convert("RGBA")


def fit_background(image, settings):
    """Fill the display with minimum necessary cropping."""

    image = ImageOps.fit(
        image,
        (settings.width, settings.height),
        method=RESAMPLE,
        bleed=0.0,
        centering=(0.5, 0.5),
    )

    background = Image.new("RGB", image.size, "black")
    background.paste(image, mask=image.getchannel("A"))

    if settings.brightness != 1:
        background = ImageEnhance.Brightness(
            background
        ).enhance(settings.brightness)

    if settings.contrast != 1:
        background = ImageEnhance.Contrast(
            background
        ).enhance(settings.contrast)

    if settings.saturation != 1:
        background = ImageEnhance.Color(
            background
        ).enhance(settings.saturation)

    return background.convert("RGBA")


def get_padding(settings):
    return round(
        min(settings.width, settings.height)
        * settings.edge_padding
    )


def prepare_logo(image, settings):
    """Remove transparent margins and resize proportionally."""

    bounds = image.getchannel("A").getbbox()

    if bounds is None:
        return None

    image = image.crop(bounds)

    padding = get_padding(settings)

    max_width = max(1, min(
        round(settings.width * settings.logo_width),
        settings.width - 2 * padding,
    ))

    max_height = max(1, min(
        round(settings.height * settings.logo_max_height),
        settings.height - 2 * padding,
    ))

    scale = min(
        max_width / image.width,
        max_height / image.height,
    )

    size = (
        max(1, round(image.width * scale)),
        max(1, round(image.height * scale)),
    )

    return image.resize(size, RESAMPLE)


def logo_coordinates(logo, settings):
    """Calculate the position of a resized logo."""

    position = LogoPosition(settings.logo_position)

    width = settings.width
    height = settings.height
    padding = get_padding(settings)

    left = padding
    center_x = (width - logo.width) // 2
    right = width - logo.width - padding

    top = padding
    center_y = (height - logo.height) // 2
    bottom = height - logo.height - padding

    return {
        LogoPosition.TOP_LEFT: (left, top),
        LogoPosition.TOP_CENTER: (center_x, top),
        LogoPosition.TOP_RIGHT: (right, top),
        LogoPosition.CENTER: (center_x, center_y),
        LogoPosition.BOTTOM_LEFT: (left, bottom),
        LogoPosition.BOTTOM_CENTER: (center_x, bottom),
        LogoPosition.BOTTOM_RIGHT: (right, bottom),
    }[position]


def add_logo(background, logo, settings):
    logo = prepare_logo(logo, settings)

    if logo is None:
        return None

    x, y = logo_coordinates(logo, settings)

    if settings.logo_shadow:
        radius = max(
            1,
            round(min(background.size) * 0.008),
        )

        mask = Image.new("L", background.size, 0)

        mask.paste(
            logo.getchannel("A"),
            (x, y + radius),
        )

        mask = mask.filter(
            ImageFilter.MaxFilter(radius * 2 + 1)
        )

        mask = mask.filter(
            ImageFilter.GaussianBlur(radius)
        )

        mask = mask.point(lambda p: round(p * 0.85))

        shadow = Image.new(
            "RGBA", background.size, (0, 0, 0, 0)
        )

        shadow.putalpha(mask)
        background.alpha_composite(shadow)

    background.alpha_composite(logo, (x, y))

    return (
        x,
        y,
        x + logo.width,
        y + logo.height,
    )


def compose(
    background_data,
    logo_data=None,
    settings=RenderSettings(),
):
    """Compose artwork and an optional separate logo."""

    if background_data is None:
        background = Image.new(
            "RGBA",
            (settings.width, settings.height),
            "black",
        )
    else:
        background = fit_background(
            decode_image(background_data),
            settings,
        )

    logo_bounds = None

    if logo_data is not None:
        logo_bounds = add_logo(
            background,
            decode_image(logo_data),
            settings,
        )

    return CompositionResult(
        image=background.convert("RGB"),
        logo_bounds=logo_bounds,
    )
