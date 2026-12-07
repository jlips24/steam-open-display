"""Retrieve original Steam artwork from public CDN endpoints."""

import hashlib

from dataclasses import dataclass
from enum import StrEnum

import aiohttp


CDN_BASES = (
    "https://shared.steamstatic.com/store_item_assets/steam/apps",
    "https://cdn.cloudflare.steamstatic.com/steam/apps",
    "https://cdn.akamai.steamstatic.com/steam/apps",
)

HERO_FILENAMES = (
    "library_hero.jpg",
    "library_hero.png",
)

HEADER_FILENAMES = (
    "header.jpg",
    "header.png",
    "capsule_616x353.jpg",
    "capsule_616x353.png",
)

PORTRAIT_FILENAMES = (
    "library_600x900.jpg",
    "library_600x900.png",
)

LOGO_FILENAMES = (
    "logo.png",
    "library_logo.png",
)

MAX_DOWNLOAD_BYTES = 32 * 1024 * 1024

SUPPORTED_MIME_TYPES = {
    "image/png",
    "image/jpeg",
    "image/webp",
}


class SteamCDNError(Exception):
    """Steam CDN retrieval failed."""


class SteamAssetType(StrEnum):
    HERO = "hero"
    LANDSCAPE = "landscape"
    PORTRAIT = "portrait"
    LOGO = "logo"


ASSET_FILENAMES = {
    SteamAssetType.HERO: HERO_FILENAMES,
    SteamAssetType.LANDSCAPE: HEADER_FILENAMES,
    SteamAssetType.PORTRAIT: PORTRAIT_FILENAMES,
    SteamAssetType.LOGO: LOGO_FILENAMES,
}


@dataclass(frozen=True, slots=True)
class SteamAsset:
    id: int
    url: str
    data: bytes


@dataclass(frozen=True, slots=True)
class SteamArtwork:
    background: SteamAsset | None = None
    logo: SteamAsset | None = None


def asset_id(data):
    return (
        int.from_bytes(
            hashlib.sha256(data).digest()[:8],
            "big",
        )
        & ((1 << 63) - 1)
    )


class SteamCDNClient:
    """Download Steam assets without authentication."""

    def __init__(self):
        self._timeout = aiohttp.ClientTimeout(
            total=20,
            connect=5,
        )

    @staticmethod
    def _validate_app_id(app_id):
        if type(app_id) is not int or app_id <= 0:
            raise ValueError("Invalid Steam App ID")

    def _session(self):
        return aiohttp.ClientSession(
            timeout=self._timeout,
            cookie_jar=aiohttp.DummyCookieJar(),
            trust_env=False,
        )

    async def _download(self, session, url):
        async with session.get(
            url,
            allow_redirects=False,
        ) as response:

            if response.status in (404, 410):
                return None

            if response.status != 200:
                raise SteamCDNError(
                    f"Steam CDN returned HTTP {response.status}"
                )

            if response.content_type not in SUPPORTED_MIME_TYPES:
                raise SteamCDNError("Unsupported image MIME type")

            if (
                response.content_length is not None
                and response.content_length > MAX_DOWNLOAD_BYTES
            ):
                raise SteamCDNError("Steam asset exceeds size limit")

            data = bytearray()

            async for chunk in response.content.iter_chunked(65536):
                data.extend(chunk)

                if len(data) > MAX_DOWNLOAD_BYTES:
                    raise SteamCDNError(
                        "Steam asset exceeds size limit"
                    )

            if not data:
                raise SteamCDNError("Empty Steam asset")

            content = bytes(data)

            return SteamAsset(
                id=asset_id(content),
                url=url,
                data=content,
            )

    async def _find_asset(
        self,
        session,
        app_id,
        filenames,
    ):
        last_error = None

        for filename in filenames:
            for base in CDN_BASES:
                url = f"{base}/{app_id}/{filename}"

                try:
                    asset = await self._download(session, url)

                except (
                    aiohttp.ClientError,
                    TimeoutError,
                    OSError,
                    SteamCDNError,
                ) as error:
                    last_error = error
                    continue

                if asset is not None:
                    return asset

        if last_error is not None:
            raise SteamCDNError(
                "Unable to retrieve Steam asset"
            ) from last_error

        return None

    async def get_asset(
        self,
        app_id,
        asset_type: SteamAssetType,
    ) -> SteamAsset | None:
        """Retrieve a single asset independently."""

        self._validate_app_id(app_id)
        asset_type = SteamAssetType(asset_type)

        async with self._session() as session:
            return await self._find_asset(
                session,
                app_id,
                ASSET_FILENAMES[asset_type],
            )

    async def get_artwork(
        self,
        app_id,
        *,
        logo_enabled=True,
    ) -> SteamArtwork:
        """Maintain compatibility with the beta.2 artwork service."""

        self._validate_app_id(app_id)

        async with self._session() as session:
            background = await self._find_asset(
                session,
                app_id,
                HERO_FILENAMES,
            )

            if background is None:
                return SteamArtwork()

            logo = None

            if logo_enabled:
                logo = await self._find_asset(
                    session,
                    app_id,
                    LOGO_FILENAMES,
                )

            return SteamArtwork(
                background=background,
                logo=logo,
            )
