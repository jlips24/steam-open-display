"""Supported artwork providers."""

from enum import StrEnum


class ArtworkProvider(StrEnum):
    STEAM = "steam"
    STEAMGRIDDB = "steamgriddb"
