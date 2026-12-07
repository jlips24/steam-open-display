"""Private artwork storage and local media publication."""

from dataclasses import dataclass
from pathlib import Path

from .cache import ArtworkCache, _atomic_write


@dataclass(frozen=True, slots=True)
class ArtworkStorage:
    """Storage locations for one config entry."""

    cache_directory: Path
    media_directory: Path | None
    media_source: str | None

    @property
    def media_path(self) -> Path | None:
        if self.media_directory is None:
            return None

        return self.media_directory / "current.png"

    def create_cache(self) -> ArtworkCache:
        return ArtworkCache(self.cache_directory)

    def publish(self, png: bytes) -> bool:
        """Atomically publish the final PNG."""

        path = self.media_path

        if path is None:
            return False

        try:
            if path.read_bytes() == png:
                return False
        except FileNotFoundError:
            pass

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        _atomic_write(path, png)

        return True

    def clear(self) -> None:
        """Remove integration-owned artwork files."""

        self.create_cache().clear()

        path = self.media_path

        if path is not None:
            path.unlink(missing_ok=True)

            try:
                path.parent.rmdir()
            except OSError:
                pass


def resolve_storage(
    config_directory: str,
    media_dirs: dict[str, str],
    entry_id: str,
) -> ArtworkStorage:
    """Resolve private storage and configured local media."""

    if (
        not entry_id
        or entry_id in (".", "..")
        or not all(
            char.isascii()
            and (char.isalnum() or char in "_-")
            for char in entry_id
        )
    ):
        raise ValueError("Invalid config entry ID")

    relative = Path(
        "steam_open_display",
        entry_id,
    )

    cache_directory = (
        Path(config_directory)
        / ".storage"
        / relative
    )

    if not media_dirs:
        return ArtworkStorage(
            cache_directory=cache_directory,
            media_directory=None,
            media_source=None,
        )

    # Prefer Home Assistant's standard local media root.
    # Otherwise use the first configured media directory.
    source_id = (
        "local"
        if "local" in media_dirs
        else next(iter(media_dirs))
    )

    media_directory = (
        Path(media_dirs[source_id])
        / relative
    )

    media_source = (
        f"media-source://media_source/{source_id}/"
        f"{relative.as_posix()}/current.png"
    )

    return ArtworkStorage(
        cache_directory=cache_directory,
        media_directory=media_directory,
        media_source=media_source,
    )
