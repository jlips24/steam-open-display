"""Artwork selection and fallback logic."""

from dataclasses import dataclass

from .steamgriddb import (
    Artwork,
    ArtworkFormat,
    ContentFilters,
    DIMENSIONS,
)


@dataclass(frozen=True, slots=True)
class SelectionSettings:
    artwork_format: ArtworkFormat = ArtworkFormat.AUTOMATIC
    logo_enabled: bool = True
    logo_style: str = "official"
    artwork_styles: tuple[str, ...] = ()
    filters: ContentFilters = ContentFilters()


@dataclass(frozen=True, slots=True)
class ArtworkSelection:
    background: Artwork | None = None
    logo: Artwork | None = None
    artwork_format: ArtworkFormat | None = None
    fallback_level: int = 5


def retained_fraction(source_ratio, target_ratio):
    """Fraction of source artwork retained by cover fitting."""
    return min(
        source_ratio / target_ratio,
        target_ratio / source_ratio,
    )


def resolve_format(artwork_format, width, height):
    """Resolve the preferred artwork format."""

    if width <= 0 or height <= 0:
        raise ValueError("Invalid display dimensions")

    artwork_format = ArtworkFormat(artwork_format)

    if artwork_format != ArtworkFormat.AUTOMATIC:
        return artwork_format

    target_ratio = width / height

    return max(
        DIMENSIONS,
        key=lambda fmt: max(
            retained_fraction(w / h, target_ratio)
            for w, h in DIMENSIONS[fmt]
        ),
    )


def alternative_format(artwork_format):
    if artwork_format == ArtworkFormat.LANDSCAPE:
        return ArtworkFormat.PORTRAIT

    return ArtworkFormat.LANDSCAPE


async def first_eligible(fetch_page):
    """Preserve API ordering and paginate only if necessary."""

    page = 0

    while True:
        result = await fetch_page(page)

        if result.assets:
            return result.assets[0]

        if not result.has_next_page:
            return None

        if result.page != page or result.limit <= 0:
            return None

        page += 1


async def select_logo(client, app_id, settings):
    """Select the preferred logo, with style fallback."""

    if not settings.logo_enabled:
        return None

    logo = await first_eligible(
        lambda page: client.get_logos(
            app_id,
            styles=(settings.logo_style,),
            filters=settings.filters,
            page=page,
        )
    )

    if logo is not None:
        return logo

    return await first_eligible(
        lambda page: client.get_logos(
            app_id,
            filters=settings.filters,
            page=page,
        )
    )


async def select_artwork(
    client,
    app_id,
    width,
    height,
    settings=SelectionSettings(),
):
    """Select artwork using the ordered fallback hierarchy."""

    preferred = resolve_format(
        settings.artwork_format,
        width,
        height,
    )

    alternative = alternative_format(preferred)

    attempts = (
        (preferred, ("no_logo",)),
        (alternative, ("no_logo",)),
        (preferred, settings.artwork_styles or None),
        (alternative, settings.artwork_styles or None),
    )

    for level, (fmt, styles) in enumerate(attempts, start=1):

        background = await first_eligible(
            lambda page: client.get_grids(
                app_id,
                fmt,
                styles=styles,
                filters=settings.filters,
                page=page,
            )
        )

        if background is None:
            continue

        logo = None

        if background.style == "no_logo":
            logo = await select_logo(
                client,
                app_id,
                settings,
            )

        return ArtworkSelection(
            background=background,
            logo=logo,
            artwork_format=fmt,
            fallback_level=level,
        )

    return ArtworkSelection()
