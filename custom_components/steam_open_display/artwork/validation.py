"""Validate SteamGridDB credentials for configuration flows."""

import asyncio
import json

import aiohttp

from .steamgriddb import (
    SteamGridDBClient,
    SteamGridDBError,
    SteamGridDBAuthenticationError,
    SteamGridDBRateLimitError,
)


async def validate_credentials(
    session,
    api_key: str,
) -> str | None:
    """Return a configuration error key, or None on success."""

    if not isinstance(api_key, str) or not api_key.strip():
        return "api_key_required"

    try:
        client = SteamGridDBClient(
            session,
            api_key,
        )

        await client.validate_api_key()

    except SteamGridDBAuthenticationError:
        return "invalid_api_key"

    except SteamGridDBRateLimitError:
        return "steamgriddb_rate_limited"

    except (
        SteamGridDBError,
        aiohttp.ClientError,
        OSError,
        TimeoutError,
        json.JSONDecodeError,
        ValueError,
        TypeError,
        AttributeError,
    ):
        return "steamgriddb_cannot_connect"

    return None
