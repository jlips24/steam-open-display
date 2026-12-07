"""Minimal asynchronous SteamGridDB API client."""

from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlsplit

import aiohttp


BASE_URL = "https://www.steamgriddb.com/api/v2"
MAX_DOWNLOAD_BYTES = 32 * 1024 * 1024

SUPPORTED_MIME_TYPES = frozenset({
    "image/png",
    "image/jpeg",
    "image/webp",
})


class ArtworkFormat(StrEnum):
    AUTOMATIC = "automatic"
    LANDSCAPE = "landscape"
    PORTRAIT = "portrait"


DIMENSIONS = {
    ArtworkFormat.LANDSCAPE: (
        (460, 215),
        (920, 430),
    ),
    ArtworkFormat.PORTRAIT: (
        (600, 900),
        (342, 482),
        (660, 930),
    ),
}


class SteamGridDBError(Exception):
    """SteamGridDB request failed."""


class SteamGridDBAuthenticationError(SteamGridDBError):
    """SteamGridDB rejected the API key."""


class SteamGridDBRateLimitError(SteamGridDBError):
    """SteamGridDB rate limit reached."""


@dataclass(frozen=True, slots=True)
class ContentFilters:
    allow_nsfw: bool = False
    allow_humor: bool = False
    allow_epilepsy: bool = False


@dataclass(frozen=True, slots=True)
class Artwork:
    id: int
    url: str
    width: int
    height: int
    style: str
    mime: str
    score: int
    language: str | None
    nsfw: bool
    humor: bool
    epilepsy: bool

    @classmethod
    def from_dict(cls, data):
        return cls(
            id=int(data["id"]),
            url=data["url"],
            width=int(data["width"]),
            height=int(data["height"]),
            style=data["style"],
            mime=data["mime"],
            score=int(data.get("score") or 0),
            language=data.get("language"),
            nsfw=bool(data.get("nsfw")),
            humor=bool(data.get("humor")),
            epilepsy=bool(data.get("epilepsy")),
        )

    @property
    def aspect_ratio(self):
        return self.width / self.height


@dataclass(frozen=True, slots=True)
class ArtworkPage:
    assets: tuple[Artwork, ...]
    page: int
    limit: int
    total: int

    @property
    def has_next_page(self):
        return (self.page + 1) * self.limit < self.total


class SteamGridDBClient:
    def __init__(self, session, api_key):
        if not api_key.strip():
            raise ValueError("SteamGridDB API key is required")

        self._session = session
        self._api_key = api_key.strip()
        self._timeout = aiohttp.ClientTimeout(total=20)

    async def _request(self, endpoint, params):
        async with self._session.get(
            f"{BASE_URL}/{endpoint}",
            params=params,
            headers={
                "Authorization": f"Bearer {self._api_key}",
            },
            timeout=self._timeout,
            allow_redirects=False,
        ) as response:
            if response.status in (401, 403):
                raise SteamGridDBAuthenticationError(
                    "SteamGridDB rejected the API key"
                )

            if response.status == 429:
                raise SteamGridDBRateLimitError(
                    "SteamGridDB rate limit reached"
                )

            if response.status != 200:
                raise SteamGridDBError(
                    f"SteamGridDB HTTP {response.status}"
                )

            payload = await response.json()

        if not payload.get("success"):
            raise SteamGridDBError(
                "SteamGridDB returned an unsuccessful response"
            )

        return payload

    async def validate_api_key(self) -> None:
        """Verify API access without downloading artwork."""

        await self._request(
            "grids/steam/413150",
            {
                **self._filter_params(ContentFilters()),
                "dimensions": "460x215",
                "page": 0,
            },
        )

    @staticmethod
    def _filter_params(filters):
        return {
            "types": "static",
            "nsfw": str(filters.allow_nsfw).lower(),
            "humor": str(filters.allow_humor).lower(),
            "epilepsy": str(filters.allow_epilepsy).lower(),
        }

    @staticmethod
    def _eligible(asset, filters):
        return (
            asset.width > 0
            and asset.height > 0
            and asset.mime in SUPPORTED_MIME_TYPES
            and (filters.allow_nsfw or not asset.nsfw)
            and (filters.allow_humor or not asset.humor)
            and (filters.allow_epilepsy or not asset.epilepsy)
        )

    def _parse_page(self, payload, filters):
        assets = []

        for item in payload.get("data") or []:
            try:
                asset = Artwork.from_dict(item)
            except (KeyError, TypeError, ValueError):
                continue

            if self._eligible(asset, filters):
                assets.append(asset)

        return ArtworkPage(
            assets=tuple(assets),
            page=int(payload["page"]),
            limit=int(payload["limit"]),
            total=int(payload["total"]),
        )

    async def get_grids(
        self,
        app_id,
        artwork_format,
        *,
        styles=None,
        filters=ContentFilters(),
        page=0,
    ):
        artwork_format = ArtworkFormat(artwork_format)

        if artwork_format == ArtworkFormat.AUTOMATIC:
            raise ValueError(
                "Automatic format must be resolved before querying"
            )

        dimensions = DIMENSIONS[artwork_format]

        params = {
            **self._filter_params(filters),
            "dimensions": ",".join(
                f"{w}x{h}" for w, h in dimensions
            ),
            "page": page,
        }

        if styles:
            params["styles"] = ",".join(styles)

        payload = await self._request(
            f"grids/steam/{int(app_id)}",
            params,
        )

        result = self._parse_page(payload, filters)

        return ArtworkPage(
            assets=tuple(
                asset for asset in result.assets
                if (asset.width, asset.height) in dimensions
                and (not styles or asset.style in styles)
            ),
            page=result.page,
            limit=result.limit,
            total=result.total,
        )

    async def get_logos(
        self,
        app_id,
        *,
        styles=None,
        filters=ContentFilters(),
        page=0,
    ):
        params = {
            **self._filter_params(filters),
            "page": page,
        }

        if styles:
            params["styles"] = ",".join(styles)

        payload = await self._request(
            f"logos/steam/{int(app_id)}",
            params,
        )

        result = self._parse_page(payload, filters)

        return ArtworkPage(
            assets=tuple(
                asset for asset in result.assets
                if not styles or asset.style in styles
            ),
            page=result.page,
            limit=result.limit,
            total=result.total,
        )

    async def download(self, artwork):
        parsed = urlsplit(artwork.url)
        hostname = parsed.hostname or ""

        if (
            parsed.scheme != "https"
            or not hostname.endswith(".steamgriddb.com")
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port not in (None, 443)
        ):
            raise SteamGridDBError(
                "Untrusted artwork download URL"
            )

        # Separate session: never forward API authentication
        # or inherited session credentials to the CDN.
        async with aiohttp.ClientSession(
            timeout=self._timeout,
            cookie_jar=aiohttp.DummyCookieJar(),
        ) as session:
            async with session.get(
                artwork.url,
                allow_redirects=False,
            ) as response:
                if response.status != 200:
                    raise SteamGridDBError(
                        f"Artwork download HTTP {response.status}"
                    )

                if response.content_type not in SUPPORTED_MIME_TYPES:
                    raise SteamGridDBError(
                        "Unsupported artwork content type"
                    )

                if (
                    response.content_length is not None
                    and response.content_length > MAX_DOWNLOAD_BYTES
                ):
                    raise SteamGridDBError(
                        "Artwork exceeds download size limit"
                    )

                data = bytearray()

                async for chunk in response.content.iter_chunked(65536):
                    data.extend(chunk)

                    if len(data) > MAX_DOWNLOAD_BYTES:
                        raise SteamGridDBError(
                            "Artwork exceeds download size limit"
                        )

        return bytes(data)
