"""Persistent single-game artwork cache."""

import hashlib
import json
import logging
import os
import tempfile

from dataclasses import dataclass
from pathlib import Path
from typing import Any

_LOGGER = logging.getLogger(__name__)

CACHE_VERSION = 1

MAX_ASSET_BYTES = 32 * 1024 * 1024
MAX_RENDER_BYTES = 128 * 1024 * 1024
MAX_METADATA_BYTES = 64 * 1024

FILES = {
    "original_background": "original_background.bin",
    "background": "background.png",
    "logo": "logo.bin",
    "current": "current.png",
}


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _atomic_write(path: Path, data: bytes) -> None:
    """Replace a file without exposing partially written contents."""

    temporary = None

    try:
        with tempfile.NamedTemporaryFile(
            dir=path.parent,
            prefix=".cache-",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())

        os.replace(temporary, path)

    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _read_limited(path: Path, limit: int) -> bytes:
    with path.open("rb") as handle:
        data = handle.read(limit + 1)

    if len(data) > limit:
        raise ValueError("Cache file exceeds size limit")

    return data


@dataclass(frozen=True, slots=True)
class CachedArtwork:
    """All reusable artwork for a single Steam game."""

    app_id: int

    selection_key: str
    background_key: str
    composition_key: str

    original_background: bytes | None
    background: bytes
    logo: bytes | None
    current: bytes

    background_id: int | None = None
    logo_id: int | None = None

    achievements_unlocked: int | None = None
    achievements_total: int | None = None
    logo_selection_key: str = ""
    background_provider: str | None = None
    logo_provider: str | None = None
    embedded_logo: bool = False
    game_name: str | None = None


class ArtworkCache:
    """Synchronous disk cache.

    Call all methods through Home Assistant's executor.
    The caller must serialize cache operations.
    """

    def __init__(self, directory: Path):
        self.directory = Path(directory)

    @property
    def current_path(self) -> Path:
        return self.directory / FILES["current"]

    @property
    def metadata_path(self) -> Path:
        return self.directory / "metadata.json"

    def _read_asset(
        self,
        name: str,
        hashes: dict[str, Any],
    ) -> bytes | None:
        expected = hashes[name]

        if expected is None:
            return None

        limit = (
            MAX_ASSET_BYTES
            if name in ("original_background", "logo")
            else MAX_RENDER_BYTES
        )

        data = _read_limited(
            self.directory / FILES[name],
            limit,
        )

        if _digest(data) != expected:
            raise ValueError("Cache integrity check failed")

        return data

    def load(self) -> CachedArtwork | None:
        """Load a complete, validated cache snapshot."""

        try:
            raw = _read_limited(
                self.metadata_path,
                MAX_METADATA_BYTES,
            )

            metadata = json.loads(raw)

            if metadata["version"] != CACHE_VERSION:
                return None

            app_id = metadata["app_id"]

            if type(app_id) is not int or app_id <= 0:
                raise ValueError("Invalid cached App ID")

            hashes = metadata["hashes"]

            assets = {
                name: self._read_asset(name, hashes)
                for name in FILES
            }

            if not assets["background"] or not assets["current"]:
                raise ValueError("Missing required artwork")

            for key in (
                "selection_key",
                "background_key",
                "composition_key",
            ):
                if not isinstance(metadata[key], str):
                    raise ValueError("Invalid cache key")

            return CachedArtwork(
                app_id=app_id,
                selection_key=metadata["selection_key"],
                background_key=metadata["background_key"],
                composition_key=metadata["composition_key"],
                original_background=assets["original_background"],
                background=assets["background"],
                logo=assets["logo"],
                current=assets["current"],
                background_id=metadata.get("background_id"),
                logo_id=metadata.get("logo_id"),
                logo_selection_key=metadata.get("logo_selection_key", ""),
                background_provider=metadata.get("background_provider", None),
                logo_provider=metadata.get("logo_provider", None),
                embedded_logo=metadata.get("embedded_logo", False),
                game_name=metadata.get("game_name", None),
                achievements_unlocked=metadata.get(
                    "achievements_unlocked"
                ),
                achievements_total=metadata.get(
                    "achievements_total"
                ),
            )

        except FileNotFoundError:
            return None

        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ) as error:
            _LOGGER.warning(
                "Ignoring invalid artwork cache: %s",
                type(error).__name__,
            )
            return None

    def save(self, artwork: CachedArtwork) -> bool:
        """Save artwork, writing the metadata manifest last.

        Returns True if the final artwork file was replaced.
        """

        if type(artwork.app_id) is not int or artwork.app_id <= 0:
            raise ValueError("Invalid App ID")

        if not artwork.background or not artwork.current:
            raise ValueError("Missing required artwork")

        assets = {
            name: getattr(artwork, name)
            for name in FILES
        }

        hashes = {}

        for name, data in assets.items():
            limit = (
                MAX_ASSET_BYTES
                if name in ("original_background", "logo")
                else MAX_RENDER_BYTES
            )

            if data is not None and len(data) > limit:
                raise ValueError("Artwork exceeds cache size limit")

            hashes[name] = (
                _digest(data)
                if data is not None
                else None
            )

        metadata = {
            "version": CACHE_VERSION,
            "app_id": artwork.app_id,
            "selection_key": artwork.selection_key,
            "background_key": artwork.background_key,
            "composition_key": artwork.composition_key,
            "background_id": artwork.background_id,
            "logo_id": artwork.logo_id,
            "logo_selection_key": artwork.logo_selection_key,
            "background_provider": artwork.background_provider,
            "logo_provider": artwork.logo_provider,
            "embedded_logo": artwork.embedded_logo,
            "game_name": artwork.game_name,
            "achievements_unlocked": artwork.achievements_unlocked,
            "achievements_total": artwork.achievements_total,
            "hashes": hashes,
        }

        manifest = json.dumps(
            metadata,
            sort_keys=True,
            indent=2,
        ).encode("utf-8")

        if len(manifest) > MAX_METADATA_BYTES:
            raise ValueError("Cache metadata exceeds size limit")

        self.directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        current_changed = False

        for name, data in assets.items():
            path = self.directory / FILES[name]

            if data is None:
                path.unlink(missing_ok=True)
                continue

            # Avoid rewriting unchanged assets.
            try:
                limit = (
                    MAX_ASSET_BYTES
                    if name in ("original_background", "logo")
                    else MAX_RENDER_BYTES
                )

                existing = _read_limited(path, limit)

                if _digest(existing) == hashes[name]:
                    continue

            except (OSError, ValueError):
                pass

            _atomic_write(path, data)

            if name == "current":
                current_changed = True

        try:
            existing_manifest = _read_limited(
                self.metadata_path,
                MAX_METADATA_BYTES,
            )
        except (OSError, ValueError):
            existing_manifest = None

        if existing_manifest != manifest:
            _atomic_write(
                self.metadata_path,
                manifest,
            )

        return current_changed

    def clear(self) -> None:
        """Remove only files owned by this cache."""

        self.metadata_path.unlink(missing_ok=True)

        for filename in FILES.values():
            (self.directory / filename).unlink(
                missing_ok=True
            )

        if self.directory.exists():
            for path in self.directory.glob(".cache-*"):
                if path.is_file():
                    path.unlink(missing_ok=True)

            try:
                self.directory.rmdir()
            except OSError:
                # Preserve unrelated user files.
                pass
