"""Constants for Steam Open Display."""

DOMAIN = "steam_open_display"

CONF_REFRESH_TOKEN = "refresh_token"
CONF_STEAM_ID = "steam_id"

CONF_ACHIEVEMENT_REFRESH_INTERVAL = "achievement_refresh_interval"
DEFAULT_ACHIEVEMENT_REFRESH_INTERVAL = 30

ACHIEVEMENT_REFRESH_INTERVALS = (
    0,
    15,
    30,
    60,
    120,
    300,
    600,
)
