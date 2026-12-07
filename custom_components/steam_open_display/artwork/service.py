"""Prepare artwork using the minimum necessary rendering stages."""

import logging

from collections.abc import Awaitable, Callable
from typing import Any

from .cache import CachedArtwork
from .renderer import prepare_background, render_artwork
from .selection import select_artwork
from .settings import ArtworkSettings
from .steamgriddb import SteamGridDBClient
from .steam_cdn import SteamCDNClient
from .provider import ArtworkProvider

_LOGGER = logging.getLogger(__name__)

Executor = Callable[..., Awaitable[Any]]


class ArtworkService:
    """Download and render artwork without publishing it."""

    def __init__(
        self,
        client: SteamGridDBClient | SteamCDNClient,
        executor: Executor,
    ):
        self._client = client
        self._executor = executor

    async def prepare(
        self,
        app_id: int,
        settings: ArtworkSettings,
        *,
        unlocked: int | None = None,
        total: int | None = None,
        cached: CachedArtwork | None = None,
    ) -> CachedArtwork:
        """Prepare artwork, reusing compatible cached assets."""

        if type(app_id) is not int or app_id <= 0:
            raise ValueError("Invalid App ID")

        selection_key = settings.selection_key(app_id)

        reuse_selection = (
            cached is not None
            and cached.app_id == app_id
            and cached.selection_key == selection_key
        )

        if reuse_selection:
            original = cached.original_background
            logo = cached.logo
            background_id = cached.background_id
            logo_id = cached.logo_id

            _LOGGER.debug(
                "Reusing artwork assets for App ID %s",
                app_id,
            )

        elif settings.provider == ArtworkProvider.STEAM:
            selection = await self._client.get_artwork(
                app_id,
                logo_enabled=settings.selection.logo_enabled,
            )

            original = (
                selection.background.data
                if selection.background is not None
                else None
            )

            background_id = (
                selection.background.id
                if selection.background is not None
                else None
            )

            logo = (
                selection.logo.data
                if selection.logo is not None
                else None
            )

            logo_id = (
                selection.logo.id
                if selection.logo is not None
                else None
            )

            _LOGGER.debug(
                "Retrieved original Steam artwork for App ID %s",
                app_id,
            )

        else:
            selection = await select_artwork(
                self._client,
                app_id,
                settings.render.width,
                settings.render.height,
                settings.selection,
            )

            original = None
            logo = None
            background_id = None
            logo_id = None

            if selection.background is not None:
                original = await self._client.download(
                    selection.background
                )
                background_id = selection.background.id

            if selection.logo is not None:
                logo = await self._client.download(
                    selection.logo
                )
                logo_id = selection.logo.id

            _LOGGER.debug(
                "Selected artwork for App ID %s, fallback %s",
                app_id,
                selection.fallback_level,
            )

        background_key = settings.background_key(
            selection_key,
            background_id,
        )

        reuse_background = (
            reuse_selection
            and cached.background_key == background_key
        )

        if reuse_background:
            background = cached.background

        else:
            background = await self._executor(
                prepare_background,
                original,
                settings.render,
                settings.diffusion,
            )

            _LOGGER.debug(
                "Prepared background for App ID %s",
                app_id,
            )

        composition_key = settings.composition_key(
            background_key,
            logo_id,
            unlocked,
            total,
        )

        if (
            reuse_background
            and cached.composition_key == composition_key
        ):
            return cached

        # Executor APIs generally accept positional arguments,
        # so use a partial for keyword-only renderer arguments.
        from functools import partial

        rendered = await self._executor(
            partial(
                render_artwork,
                background,
                settings.render,
                logo_data=logo,
                unlocked=unlocked,
                total=total,
                achievements=settings.achievements,
            )
        )

        return CachedArtwork(
            app_id=app_id,
            selection_key=selection_key,
            background_key=background_key,
            composition_key=composition_key,
            original_background=original,
            background=background,
            logo=logo,
            current=rendered.png,
            background_id=background_id,
            logo_id=logo_id,
            achievements_unlocked=unlocked,
            achievements_total=total,
        )
