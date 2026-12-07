# Steam Open Display

A native Home Assistant custom integration for real-time Steam gameplay
detection, achievement tracking, and customizable game artwork generation
for e-paper displays, dashboards, and other Home Assistant automations.

## New in v0.3.0-beta.3

### Four predefined screen layouts

| Layout | Artwork | Information |
| --- | --- | --- |
| Classic Artwork | Full-screen artwork | Game logo and achievement overlay |
| Information Card | Uncropped landscape capsule | Game name and circular achievement progress |
| Library Card | Uncropped portrait capsule | Game name and achievement statistics |
| Achievements Only | No background artwork | Game logo, trophy, achievement counts and progress |

Card layouts support landscape and portrait displays.
They use a consistent native blue background, or black
for monochrome and grayscale displays.

Controlled diffusion processes game artwork only.
Logos, card backgrounds, text and progress graphics are
composed without controlled diffusion.

### Independent artwork and logo sources

| Provider | Artwork | Logos | API key |
| --- | --- | --- | --- |
| Steam Original Assets | Library heroes and capsules | Original Steam logos | Not required |
| SteamGridDB | Community artwork | Community logos | Required |

Artwork and logo providers can be configured independently.

When Steam Original Assets cannot find an asset, SteamGridDB
is used as a fallback if an API key is configured. Artwork and
logo fallback are independent. Temporary provider failures are
retried rather than silently switching providers.

SteamGridDB does not automatically fall back to Steam.

### Upgrading from earlier betas

Existing installations default to Classic Artwork and retain
their selected artwork provider. The logo provider initially
matches the existing artwork provider.

Manual artwork orientation, logo placement, logo sizing and
achievement overlay sizing have been replaced by predefined
layout geometry.

Existing Steam authentication and SteamGridDB credentials
are preserved.

### Known limitations

- Steam asset availability varies by game.
- Newer hash-based Steam CDN asset paths are not yet supported.
- SteamGridDB content filters do not apply to original Steam assets.
- Physical color reproduction depends on the receiving display.
- A single output profile is supported per configured Steam account.

## Features

### Steam connectivity

- Passwordless Steam QR authentication
- Real-time, event-driven gameplay detection
- Gameplay detection while appearing Invisible
- Gameplay detection across Steam devices
- Current game name and App ID
- Achievement progress for the currently running game
- Configurable achievement refresh interval
- Automatic reconnection and persistent authentication
- No periodic achievement requests while idle

### Artwork generation

- Four predefined, responsive screen layouts
- Independent Steam and SteamGridDB artwork and logo sources
- Optional SteamGridDB fallback for missing original assets
- Uncropped landscape and portrait capsules in card layouts
- Configurable artwork styles and content filters
- Brightness, contrast, and saturation adjustments
- Achievement counts, progress indicators, and perfect-game displays
- Configurable output resolution
- Eight output color profiles
- Optional controlled artwork error diffusion
- Persistent, independently keyed artwork and logo caching
- Automatic regeneration when relevant achievement counts change
- Native Home Assistant image entity and local media-source publication

Artwork generation is optional and works independently of any specific
display integration.

## Requirements

- Home Assistant 2026.12.0 or newer
- Steam account
- Steam mobile app for QR authentication
- SteamGridDB API key (only required when using SteamGridDB)

No companion server, Node.js runtime, Steam Web API key, or additional
Python dependencies are required.

## Installation

1. Open HACS.
2. Open the Custom repositories menu.
3. Add this repository as an Integration.
4. Download Steam Open Display.
5. Restart Home Assistant.
6. Add Steam Open Display through Settings > Devices & services.
7. Scan the authentication QR code using the Steam mobile app.
8. Approve the login and submit the Home Assistant configuration form.

For existing installations, update through HACS and restart Home
Assistant. Existing Steam authentication and achievement settings
are preserved.

## Entities

| Entity | Type | Description |
| --- | --- | --- |
| Current game | Sensor | Name of the currently running Steam game |
| Current game App ID | Sensor | Steam application ID; 0 when idle |
| Gaming | Binary sensor | Whether a Steam game is running |
| Achievements unlocked | Sensor | Number of unlocked achievements |
| Achievements total | Sensor | Total achievements for the current game |
| Connection status | Sensor | Current Steam connection state |
| Game artwork | Image | Latest generated game artwork |
| Artwork status | Sensor | Current artwork generation status |
| Artwork App ID | Sensor | Steam App ID represented by the latest artwork |

The three artwork entities are created when artwork generation is enabled.

Gameplay presence is event-driven through a persistent Steam connection.
It does not rely on periodic Steam Web API requests.

Game metadata and achievement counts are retrieved when a game starts,
changes, or is detected after reconnecting.

Game metadata is cleared when gameplay ends. Gameplay-related entities
become unavailable when the Steam connection is lost.

The artwork image retains the last published artwork when gameplay ends.

## Configuration

Navigate to Settings > Devices & services > Steam Open Display > Configure.

Settings are organized into five categories. Saving changed settings
automatically reloads the integration without requiring Steam
reauthentication.

### Artwork & logo sources

Enable artwork generation and select one of the four screen layouts.

The next form displays the source options applicable to that layout.

Classic Artwork supports a separate game logo. Information Card
and Library Card use complete, uncropped capsules without a separate
logo. Achievements Only uses a standalone logo without background
artwork.

Classic Artwork prefers logo-free SteamGridDB artwork when composing
separate logos. Alternative formats and styles may be used when
preferred assets are unavailable.

Disabling separate logos does not remove embedded artwork logos.

### SteamGridDB credentials

API keys are available at:
https://www.steamgriddb.com/profile/preferences/api

A key is required when SteamGridDB is selected as an active source.
When using Steam Original Assets, a key is optional and enables
fallback for missing artwork and logos.

Leave the API key field blank to retain an existing key.
Use the removal toggle to remove optional credentials.

Stored keys are not prepopulated into the configuration form.
Steam CDN requests do not contain Steam authentication tokens
or SteamGridDB credentials.

### Display settings

Configure the output image width, height, and color capabilities.

| Profile | Colors |
| --- | --- |
| Full color (RGB) | Conventional full-color displays |
| Monochrome | Black and white |
| Grayscale | Four grayscale levels |
| BWR | Black, white, red |
| BWY | Black, white, yellow |
| BWRY | Black, white, red, yellow |
| Spectra 6 | Black, white, red, yellow, green, blue |
| ACeP 7 | Black, white, red, yellow, green, blue, orange |

Controlled diffusion is optional and disabled by default.
It reduces propagated quantization error, trading some color
accuracy for less visible dithering noise.

Only game artwork receives controlled diffusion. Card backgrounds,
logos and generated information are not processed by it.

A strength of 0% directly maps artwork to the selected palette.
A strength of 100% applies full controlled error diffusion.

For conventional screens, use full-color RGB.

For ACeP 7 displays, 35% is a recommended starting point based on
development testing with a Waveshare 5.65-inch seven-color panel.

Other limited-color profiles have not yet been physically validated.

The output remains a PNG image. The receiving display integration
is responsible for final color conversion and refresh.

### Artwork appearance

Configure brightness, contrast, saturation, applicable artwork
and logo styles, content filters and Classic Artwork logo shadows.

Information Card and Library Card do not prioritize logo-free
artwork because their capsules are displayed without cropping
or separate logo composition.

NSFW, humorous, and epilepsy-flagged SteamGridDB assets are
excluded by default.

Available settings depend on the selected layout and sources,
including whether SteamGridDB fallback is available.

### Achievements

Configure achievement visibility and refresh interval.

Achievements Only always displays achievement information.

Available refresh intervals:

- On game launch only
- 15 seconds
- 30 seconds (default)
- 1 minute
- 2 minutes
- 5 minutes
- 10 minutes

Disabling periodic refresh does not disable the initial achievement
lookup when a game starts or the connection is restored.

Achievement requests are only made while gaming.

Achievement counts are supplied by Steam and may be cached on Steam's
servers. Newly unlocked achievements may not appear immediately.

Games with all achievements unlocked receive a perfect-game display.

## Using generated artwork

The Game artwork image entity exposes the latest generated PNG.

When a Home Assistant media directory is available, the image entity
also exposes a media_source attribute containing a local media-source
URI for use in compatible integrations and automations.

The image entity's timestamp changes when newly published artwork
differs from the previous artwork or represents a different game.

Artwork status values:

| Status | Meaning |
| --- | --- |
| Idle | No active artwork request |
| Loading | Preparing artwork |
| Ready | Artwork successfully generated |
| No artwork available | No eligible background artwork found for a layout requiring it |
| Error | Temporary artwork generation failure |
| Authentication required | SteamGridDB rejected the API key |

The Artwork App ID sensor identifies the game represented by the
published image. It may differ from the current gameplay App ID while
new artwork is being prepared.

### OpenDisplay and other displays

Steam Open Display does not directly control physical displays.

Use Home Assistant automations to send generated artwork to OpenDisplay
or another compatible display integration.

Display refresh timing, idle behavior, and display selection are
controlled by those automations.

Ready-made automation blueprints are planned for a future release.

## Caching and storage

The integration maintains a persistent cache of the most recently
generated artwork for each configured Steam account.

Original assets, processed backgrounds, and composed artwork are
reused when their relevant settings have not changed.

Achievement-only updates can reuse the processed background and
logo without downloading artwork again.

The latest cached artwork is restored after restarting Home Assistant.

Removing the integration's config entry removes its owned artwork
cache and published media file.

## Security and privacy

Steam authentication tokens and SteamGridDB API keys are stored in
Home Assistant's config entry storage. They are not encrypted at rest.

Protect Home Assistant backups and configuration files accordingly.

SteamGridDB credentials are sent to the SteamGridDB API and are not
forwarded to artwork download servers.

Artwork generation uses Steam App IDs to request game artwork.
Achievement overlays are composed locally.

## Troubleshooting

### Repeated Steam disconnections

Running multiple instances of this integration against the same Steam
account may cause competing Steam sessions.

If you experience repeated disconnections or EResult 34
(LogonSessionReplaced), ensure that only one instance of Steam Open
Display is connected to your account.

The integration automatically attempts to reconnect after a
disconnection.

### Missing game metadata or achievements

Some games may not expose achievement progress or metadata through
Steam's services. Missing values are represented as unknown rather
than zero.

### Steam authentication required

If Steam invalidates the saved authentication token, Home Assistant
will prompt you to authenticate again using a QR code.

### SteamGridDB authentication required

Open the SteamGridDB credentials category and verify or replace
your API key.

### Missing artwork

Some games may not have eligible artwork from the selected provider.

Steam Original Assets can fall back to SteamGridDB when a key is
configured. Missing assets are periodically retried while the game
remains active.

Achievements Only does not require background artwork and can
display the game name when a standalone logo is unavailable.

### Artwork does not refresh on a physical display

Check the Game artwork entity, Artwork status, and Artwork App ID.

If artwork is being generated correctly, check the automation
responsible for uploading it to your display.

## Development roadmap

| Version | Milestone |
| --- | --- |
| v0.1.0 | Steam authentication and gameplay presence |
| v0.2.0 | Game metadata and achievement tracking |
| v0.3.0 | Display-independent artwork generation |
| v0.4.0 | Display automation blueprints and examples |
| v0.5.0 | Reliability, documentation, and polish |
| v1.0.0 | Stable release |

## Development status

Version 0.3.0-beta.3 is currently in beta.

Steam connectivity, achievement tracking, and artwork generation
are implemented. Live Home Assistant deployment and physical
display acceptance testing are in progress.

This project is unofficial and is not affiliated with Valve,
SteamGridDB, or OpenDisplay.

## Post-v1.0 enhancements

### Smart cropping
- Identify visually important regions of background artwork.
- Preserve characters, faces, and focal points where possible.
- Adjust the crop position without increasing the amount cropped.
- Maintain full-screen coverage and original aspect ratio.
- Fall back to center cropping when no reliable focal point is found.

### Smart logo placement
- Automatically evaluate alternative logo positions.
- Prefer areas with low visual complexity and strong contrast.
- Avoid obscuring important subjects in the artwork.
- Coordinate placement with the achievement overlay.
- Consider optional advanced placement controls.

Both features should prioritize local image analysis without
requiring external AI services or additional API keys.
These enhancements are outside the scope of v1.0.
