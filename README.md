# Steam Open Display

A native Home Assistant custom integration for real-time Steam gameplay
detection and OpenDisplay artwork automation.

## Features

### Currently implemented

- Passwordless Steam QR authentication
- Real-time gameplay detection through Steam's client protocol
- Gameplay detection while appearing Invisible
- Automatic reconnection
- Persistent authentication
- Current game App ID sensor
- Gaming binary sensor
- Connection status sensor

### Planned

- Current game metadata
- Achievement tracking
- SteamGridDB artwork and logo composition
- Automatic OpenDisplay artwork updates
- Configurable idle display behavior

## Requirements

- Home Assistant 2026.12.0 or newer
- Steam account
- Steam mobile app for QR authentication

No companion server, Node.js runtime, or Steam Web API key is required
for gameplay presence detection.

## Installation

1. Open HACS.
2. Open the Custom repositories menu.
3. Add this repository as an Integration.
4. Download Steam Open Display.
5. Restart Home Assistant.
6. Add Steam Open Display through Settings > Devices & services.
7. Scan the authentication QR code using the Steam mobile app.

## Development status

Early development preview. OpenDisplay artwork functionality is not
yet implemented.

This project is unofficial and is not affiliated with Valve.
