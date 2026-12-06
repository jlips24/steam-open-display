# Steam Open Display

A native Home Assistant custom integration for real-time Steam gameplay
detection, achievement tracking, and planned OpenDisplay artwork automation.

## Features

### Currently implemented

- Passwordless Steam QR authentication
- Real-time gameplay detection through Steam's client protocol
- Gameplay detection while appearing Invisible
- Gameplay detection across Steam devices
- Current game name and App ID
- Achievement progress for the currently running game
- Configurable achievement refresh interval
- Automatic reconnection
- Persistent authentication
- No periodic achievement requests while idle

### Planned

- SteamGridDB artwork and logo composition
- Automatic OpenDisplay display discovery
- Display-aware artwork selection and composition
- Automatic OpenDisplay artwork updates
- Configurable idle display behavior

## Requirements

- Home Assistant 2026.12.0 or newer
- Steam account
- Steam mobile app for QR authentication

No companion server, Node.js runtime, Steam Web API key, or additional
Python dependencies are required for the currently implemented features.

## Installation

1. Open HACS.
2. Open the Custom repositories menu.
3. Add this repository as an Integration.
4. Download Steam Open Display.
5. Restart Home Assistant.
6. Add Steam Open Display through Settings > Devices & services.
7. Scan the authentication QR code using the Steam mobile app.
8. Approve the login and submit the Home Assistant configuration form.

## Entities

| Entity | Type | Description |
| --- | --- | --- |
| Current game | Sensor | Name of the currently running Steam game |
| Current game App ID | Sensor | Steam application ID; 0 when idle |
| Gaming | Binary sensor | Whether a Steam game is running |
| Achievements unlocked | Sensor | Number of unlocked achievements for the current game |
| Achievements total | Sensor | Total achievements for the current game |
| Connection status | Sensor | Current Steam connection state |

Gameplay presence is event-driven through a persistent Steam connection.
It does not rely on periodic Steam Web API requests.

Game metadata and achievement counts are retrieved when a game starts,
changes, or is detected after reconnecting.

Game metadata is cleared when gameplay ends. Gameplay-related entities
become unavailable when the Steam connection is lost.

## Configuration

After installation, navigate to Settings > Devices & services >
Steam Open Display > Configure.

### Achievement refresh interval

Controls how frequently achievement progress is refreshed while gaming.

Available options:

- Disabled
- 15 seconds
- 30 seconds (default)
- 1 minute
- 2 minutes
- 5 minutes
- 10 minutes

Disabling periodic refresh does not disable the initial achievement
lookup when a game starts or the connection is restored.

Changing this setting reloads the integration without requiring
reauthentication.

Achievement counts are supplied by Steam and may be cached on Steam's
servers. Newly unlocked achievements may not appear immediately.

## Troubleshooting

### Repeated disconnections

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

### Authentication required

If Steam invalidates the saved authentication token, Home Assistant
will prompt you to authenticate again using a QR code.

## Development roadmap

| Version | Milestone |
| --- | --- |
| v0.1.0 | Steam authentication and gameplay presence |
| v0.2.0 | Game metadata and achievement tracking |
| v0.3.0 | SteamGridDB artwork and logo composition |
| v0.4.0 | OpenDisplay integration |
| v0.5.0 | Configuration and polish |
| v1.0.0 | Stable release |

## Development status

Early development preview. Steam gameplay detection, game metadata,
and achievement tracking are implemented.

OpenDisplay artwork functionality is not yet implemented.

This project is unofficial and is not affiliated with Valve.
