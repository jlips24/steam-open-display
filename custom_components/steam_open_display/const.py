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


# Artwork configuration
CONF_ARTWORK_ENABLED = "artwork_enabled"
CONF_ARTWORK_PROVIDER = "artwork_provider"
CONF_LOGO_PROVIDER = "logo_provider"
CONF_SCREEN_LAYOUT = "screen_layout"

ARTWORK_PROVIDER_STEAM = "steam"
ARTWORK_PROVIDER_STEAMGRIDDB = "steamgriddb"
CONF_STEAMGRIDDB_API_KEY = "steamgriddb_api_key"

# Output profile
CONF_OUTPUT_WIDTH = "output_width"
CONF_OUTPUT_HEIGHT = "output_height"
CONF_COLOR_PROFILE = "color_profile"
CONF_DIFFUSION_ENABLED = "diffusion_enabled"
CONF_DIFFUSION_STRENGTH = "diffusion_strength"

# Artwork selection and adjustments
CONF_ARTWORK_FORMAT = "artwork_format"
CONF_ARTWORK_STYLES = "artwork_styles"
CONF_ALLOW_NSFW = "allow_nsfw"
CONF_ALLOW_HUMOR = "allow_humor"
CONF_ALLOW_EPILEPSY = "allow_epilepsy"
CONF_BRIGHTNESS = "brightness"
CONF_CONTRAST = "contrast"
CONF_SATURATION = "saturation"

# Logo
CONF_LOGO_ENABLED = "logo_enabled"
CONF_LOGO_STYLE = "logo_style"
CONF_LOGO_POSITION = "logo_position"
CONF_LOGO_WIDTH = "logo_width"
CONF_LOGO_SHADOW = "logo_shadow"

# Achievement overlay
CONF_ACHIEVEMENT_OVERLAY_ENABLED = "achievement_overlay_enabled"
CONF_ACHIEVEMENT_OVERLAY_WIDTH = "achievement_overlay_width"

DEFAULT_ARTWORK_OPTIONS = {
    CONF_ARTWORK_ENABLED: False,
    CONF_ARTWORK_PROVIDER: ARTWORK_PROVIDER_STEAMGRIDDB,
    CONF_SCREEN_LAYOUT: "classic",
    CONF_STEAMGRIDDB_API_KEY: "",
    CONF_OUTPUT_WIDTH: 600,
    CONF_OUTPUT_HEIGHT: 448,
    CONF_COLOR_PROFILE: "rgb",
    CONF_DIFFUSION_ENABLED: False,
    CONF_DIFFUSION_STRENGTH: 35,
    CONF_ARTWORK_FORMAT: "automatic",
    CONF_ARTWORK_STYLES: [],
    CONF_ALLOW_NSFW: False,
    CONF_ALLOW_HUMOR: False,
    CONF_ALLOW_EPILEPSY: False,
    CONF_BRIGHTNESS: 100,
    CONF_CONTRAST: 100,
    CONF_SATURATION: 100,
    CONF_LOGO_ENABLED: True,
    CONF_LOGO_STYLE: "official",
    CONF_LOGO_POSITION: "top_center",
    CONF_LOGO_WIDTH: 65,
    CONF_LOGO_SHADOW: True,
    CONF_ACHIEVEMENT_OVERLAY_ENABLED: True,
    CONF_ACHIEVEMENT_OVERLAY_WIDTH: 55,
}
