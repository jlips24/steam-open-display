"""Prepare artwork using independently cached rendering stages."""

from collections.abc import Awaitable, Callable
from dataclasses import replace
from functools import partial
from typing import Any

from .assets import AssetResolver
from .cache import CachedArtwork
from .card_renderer import prepare_card, render_card
from .layouts import ScreenLayout
from .renderer import prepare_background, render_artwork
from .settings import ArtworkSettings


Executor = Callable[..., Awaitable[Any]]


class ArtworkService:
    """Download and compose artwork without publishing it."""

    def __init__(
        self,
        resolver: AssetResolver,
        executor: Executor,
    ):
        self._resolver = resolver
        self._executor = executor

    async def prepare(
        self,
        app_id: int,
        settings: ArtworkSettings,
        *,
        unlocked: int | None = None,
        total: int | None = None,
        game_name: str | None = None,
        cached: CachedArtwork | None = None,
        refresh_missing: bool = False,
    ) -> CachedArtwork:

        if type(app_id) is not int or app_id <= 0:
            raise ValueError("Invalid App ID")

        settings = replace(
            settings,
            fallback_available=self._resolver.fallback_available,
        )

        if cached is not None and cached.app_id != app_id:
            cached = None

        selection_key = settings.selection_key(app_id)
        logo_key = settings.logo_selection_key(app_id)

        original = None
        background_id = None
        background_provider = None
        embedded_logo = False

        if settings.uses_artwork:
            reuse = (
                cached is not None
                and cached.selection_key == selection_key
                and not (
                    refresh_missing
                    and cached.original_background is None
                )
            )

            if reuse:
                original = cached.original_background
                background_id = cached.background_id
                background_provider = cached.background_provider
                embedded_logo = cached.embedded_logo
            else:
                asset = await self._resolver.artwork(
                    app_id,
                    settings.layout,
                    settings.provider,
                    settings.selection,
                    settings.render.width,
                    settings.render.height,
                )

                if asset is not None:
                    original = asset.data
                    background_id = asset.id
                    background_provider = asset.provider.value
                    embedded_logo = asset.embedded_logo

        logo = None
        logo_id = None
        logo_provider = None

        needs_logo = (
            settings.uses_logo
            and not (
                settings.layout == ScreenLayout.CLASSIC
                and embedded_logo
            )
        )

        if needs_logo:
            reuse = (
                cached is not None
                and cached.logo_selection_key == logo_key
                and not cached.embedded_logo
                and not (
                    refresh_missing
                    and cached.logo is None
                )
            )

            if reuse:
                logo = cached.logo
                logo_id = cached.logo_id
                logo_provider = cached.logo_provider
            else:
                asset = await self._resolver.logo(
                    app_id,
                    settings.effective_logo_provider,
                    settings.selection,
                )

                if asset is not None:
                    logo = asset.data
                    logo_id = asset.id
                    logo_provider = asset.provider.value

        if game_name is None and cached is not None:
            game_name = cached.game_name

        background_key = settings.background_key(
            selection_key,
            background_id,
            background_provider=background_provider,
            logo_id=logo_id,
            logo_provider=logo_provider,
        )

        reuse_background = (
            cached is not None
            and cached.background_key == background_key
        )

        if reuse_background:
            background = cached.background

        elif settings.layout == ScreenLayout.CLASSIC:
            background = await self._executor(
                prepare_background,
                original,
                settings.render,
                settings.diffusion,
            )

        else:
            prepared = await self._executor(
                partial(
                    prepare_card,
                    original,
                    settings.render,
                    settings.layout,
                    settings.color_profile,
                    settings.diffusion,
                    logo_data=logo,
                )
            )

            background = prepared.png

        composition_key = settings.composition_key(
            background_key,
            logo_id,
            unlocked,
            total,
            logo_provider=logo_provider,
            game_name=game_name,
        )

        if (
            reuse_background
            and cached.composition_key == composition_key
            and cached.logo_selection_key == logo_key
        ):
            return replace(
                cached,
                achievements_unlocked=unlocked,
                achievements_total=total,
                game_name=game_name,
            )

        achievements = settings.effective_achievements

        if settings.layout == ScreenLayout.CLASSIC:
            operation = partial(
                render_artwork,
                background,
                settings.render,
                logo_data=logo,
                unlocked=unlocked,
                total=total,
                achievements=achievements,
            )

        else:
            operation = partial(
                render_card,
                background,
                settings.render,
                settings.layout,
                settings.color_profile,
                game_name=game_name,
                logo_data=logo,
                unlocked=unlocked,
                total=total,
                achievements=achievements,
            )

        rendered = await self._executor(operation)

        return CachedArtwork(
            app_id=app_id,
            selection_key=selection_key,
            logo_selection_key=logo_key,
            background_key=background_key,
            composition_key=composition_key,
            original_background=original,
            background=background,
            logo=logo,
            current=rendered.png,
            background_id=background_id,
            logo_id=logo_id,
            background_provider=background_provider,
            logo_provider=logo_provider,
            embedded_logo=embedded_logo,
            game_name=game_name,
            achievements_unlocked=unlocked,
            achievements_total=total,
        )
