"""Retrieve original Steam library artwork."""

from dataclasses import dataclass
import hashlib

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

LOGO_FILENAMES = (
    "logo.png",
    "library_logo.png",
)

MAX_DOWNLOAD_BYTES = 32 * 1024 * 1024

SUPPORTED_MIME_TYPES = frozenset({
    "image/png",
    "image/jpeg",
    "image/webp",
})


class SteamCDNError(Exception):
    """Steam CDN request failed."""


@dataclass(frozen=True, slots=True)
class SteamAsset:
    """Downloaded original Steam artwork."""

    id: int
    url: str
    data: bytes


@dataclass(frozen=True, slots=True)
class SteamArtwork:
    """Original background and optional separate logo."""

    background: SteamAsset | None = None
    logo: SteamAsset | None = None


def asset_id(data: bytes) -> int:
    """Generate a deterministic identity from asset contents."""

    return int.from_bytes(
        hashlib.sha256(data).digest()[:8],
        byteorder="big",
    ) & ((1 << 63) - 1)


class SteamCDNClient:
    """Download public Steam artwork without credentials."""

    def __init__(self):
        self._timeout = aiohttp.ClientTimeout(
            total=20,
            connect=5,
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
                    f"Steam CDN HTTP {response.status}"
                )

            if response.content_type not in SUPPORTED_MIME_TYPES:
                raise SteamCDNError(
                    "Unsupported Steam artwork content type"
                )

            if (
                response.content_length is not None
                and response.content_length > MAX_DOWNLOAD_BYTES
            ):
                raise SteamCDNError(
                    "Steam artwork exceeds download size limit"
                )

            data = bytearray()

            async for chunk in response.content.iter_chunked(65536):
                data.extend(chunk)

                if len(data) > MAX_DOWNLOAD_BYTES:
                    raise SteamCDNError(
                        "Steam artwork exceeds download size limit"
                    )

            if not data:
                raise SteamCDNError(
                    "Steam CDN returned an empty asset"
                )

        content = bytes(data)

        return SteamAsset(
            id=asset_id(content),
            url=url,
            data=content,
        )

    async def _find_asset(self, session, app_id, filenames):
        last_error = None

        for filename in filenames:
            for base in CDN_BASES:
                url = f"{base}/{app_id}/{filename}"

                try:
                    asset = await self._download(
                        session,
                        url,
                    )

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

        # Do not mistake temporary failures for missing artwork.
        if last_error is not None:
            raise SteamCDNError(
                "Unable to retrieve original Steam artwork"
            ) from last_error

        return None

    async def get_artwork(
        self,
        app_id: int,
        *,
        logo_enabled: bool = True,
    ) -> SteamArtwork:
        """Retrieve original library hero and optional logo."""

        if type(app_id) is not int or app_id <= 0:
            raise ValueError("Invalid App ID")

        async with aiohttp.ClientSession(
            timeout=self._timeout,
            cookie_jar=aiohttp.DummyCookieJar(),
            trust_env=False,
        ) as session:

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
