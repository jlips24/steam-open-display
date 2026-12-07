"""Independent artwork and logo provider selection."""

from dataclasses import dataclass, replace

from .layouts import ScreenLayout
from .provider import ArtworkProvider
from .selection import (
    SelectionSettings,
    select_artwork,
    select_logo,
)
from .steam_cdn import SteamAssetType, SteamCDNClient
from .steamgriddb import ArtworkFormat, SteamGridDBClient


@dataclass(frozen=True, slots=True)
class SelectedAsset:
    id: int
    data: bytes
    provider: ArtworkProvider
    embedded_logo: bool = False


STEAM_ASSET_TYPES = {
    ScreenLayout.CLASSIC: SteamAssetType.HERO,
    ScreenLayout.INFORMATION: SteamAssetType.LANDSCAPE,
    ScreenLayout.LIBRARY: SteamAssetType.PORTRAIT,
}


class AssetResolver:
    """Resolve artwork and logos independently."""

    def __init__(
        self,
        steam: SteamCDNClient,
        steamgriddb: SteamGridDBClient | None = None,
    ):
        self._steam = steam
        self._steamgriddb = steamgriddb

    @property
    def fallback_available(self):
        return self._steamgriddb is not None

    async def _steam_asset(self, app_id, asset_type):
        asset = await self._steam.get_asset(
            app_id,
            asset_type,
        )

        if asset is None:
            return None

        return SelectedAsset(
            id=asset.id,
            data=asset.data,
            provider=ArtworkProvider.STEAM,
        )

    async def _grid_asset(
        self,
        app_id,
        layout,
        settings,
        width,
        height,
    ):
        client = self._steamgriddb

        if client is None:
            return None

        if layout == ScreenLayout.CLASSIC:
            selection = await select_artwork(
                client,
                app_id,
                width,
                height,
                replace(
                    settings,
                    logo_enabled=False,
                ),
            )

            asset = selection.background

        else:
            artwork_format = (
                ArtworkFormat.LANDSCAPE
                if layout == ScreenLayout.INFORMATION
                else ArtworkFormat.PORTRAIT
            )

            # No logo-free preference for uncropped cards.
            # An explicit no_logo style is ignored here.
            styles = tuple(
                style for style in settings.artwork_styles
                if style != "no_logo"
            )

            page_number = 0
            asset = None

            while True:
                page = await client.get_grids(
                    app_id,
                    artwork_format,
                    styles=styles or None,
                    filters=settings.filters,
                    page=page_number,
                )

                if page.assets:
                    asset = page.assets[0]
                    break

                if (
                    not page.has_next_page
                    or page.page != page_number
                    or page.limit <= 0
                ):
                    break

                page_number += 1

        if asset is None:
            return None

        return SelectedAsset(
            id=asset.id,
            data=await client.download(asset),
            provider=ArtworkProvider.STEAMGRIDDB,
            embedded_logo=asset.style != "no_logo",
        )

    async def artwork(
        self,
        app_id,
        layout,
        provider,
        settings: SelectionSettings,
        width,
        height,
    ):
        layout = ScreenLayout(layout)
        provider = ArtworkProvider(provider)

        if layout == ScreenLayout.ACHIEVEMENTS:
            return None

        if provider == ArtworkProvider.STEAM:
            asset = await self._steam_asset(
                app_id,
                STEAM_ASSET_TYPES[layout],
            )

            if asset is not None:
                return asset

        return await self._grid_asset(
            app_id,
            layout,
            settings,
            width,
            height,
        )

    async def logo(
        self,
        app_id,
        provider,
        settings: SelectionSettings,
    ):
        provider = ArtworkProvider(provider)

        if provider == ArtworkProvider.STEAM:
            asset = await self._steam_asset(
                app_id,
                SteamAssetType.LOGO,
            )

            if asset is not None:
                return asset

        if self._steamgriddb is None:
            return None

        asset = await select_logo(
            self._steamgriddb,
            app_id,
            replace(settings, logo_enabled=True),
        )

        if asset is None:
            return None

        return SelectedAsset(
            id=asset.id,
            data=await self._steamgriddb.download(asset),
            provider=ArtworkProvider.STEAMGRIDDB,
        )
