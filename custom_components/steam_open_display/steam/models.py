from dataclasses import dataclass
from enum import StrEnum


class ConnectionState(StrEnum):
    CONNECTING = "connecting"
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    AUTHENTICATION_REQUIRED = "authentication_required"


@dataclass(frozen=True, slots=True)
class SteamState:
    connection: ConnectionState = ConnectionState.DISCONNECTED
    app_id: int | None = None
    playing_blocked: bool | None = None

    @property
    def available(self) -> bool:
        return (
            self.connection == ConnectionState.CONNECTED
            and self.app_id is not None
        )

    @property
    def is_gaming(self) -> bool | None:
        if not self.available:
            return None

        return self.app_id != 0


class SteamAuthenticationError(Exception):
    def __init__(self, result: int):
        self.result = result
        super().__init__(
            f"Steam authentication rejected: EResult={result}"
        )
