import asyncio
import base64
import json
import time
import logging

import aiohttp
from . import steam_pb2 as pb

from .models import SteamAuthenticationError
from .unified import UnifiedDispatcher

from .protocol import (
    EMsg,
    PROTOCOL_VERSION,
    encode_message,
    decode_messages,
)

DIRECTORY_URL = (
    "https://api.steampowered.com/"
    "ISteamDirectory/GetCMListForConnect/v1/"
)


_LOGGER = logging.getLogger(__name__)


def log(message):
    _LOGGER.debug("%s", message)


def get_steam_id(token):
    payload = token.split(".")[1]
    payload += "=" * (-len(payload) % 4)

    claims = json.loads(base64.urlsafe_b64decode(payload))
    return int(claims["sub"])


class SteamClient:
    def __init__(self, refresh_token, on_state=None):
        self.refresh_token = refresh_token
        self.on_state = on_state
        self.authenticated_at = None
        self.steam_id = get_steam_id(refresh_token)
        self.session_id = 0

        self.ws = None
        self.heartbeat_task = None
        self.task_group = None
        self.authenticated = False
        self.last_received = None
        self.last_heartbeat_sent = None
        self.last_heartbeat_ack = None

        self.playing_app = None
        self.playing_blocked = None
        self.unified = UnifiedDispatcher(self)

    async def discover_servers(self, session):
        async with session.get(
            DIRECTORY_URL,
            params={
                "cellid": 0,
                "cmtype": "websockets",
                "maxcount": 10,
            },
        ) as response:
            response.raise_for_status()
            data = await response.json()

        return [
            f"wss://{server['endpoint']}/cmsocket/"
            for server in data["response"]["serverlist"]
        ]

    async def send(self, emsg, body, anonymous=False):
        data = encode_message(
            emsg,
            body,
            steam_id=0 if anonymous else self.steam_id,
            session_id=self.session_id,
        )

        await self.ws.send_bytes(data)

    async def login(self):
        await self.send(
            EMsg.CLIENT_HELLO,
            pb.CMsgClientHello(
                protocol_version=PROTOCOL_VERSION,
            ),
            anonymous=True,
        )

        await self.send(
            EMsg.CLIENT_LOGON,
            pb.CMsgClientLogon(
                protocol_version=PROTOCOL_VERSION,
                client_package_version=1561159470,
                client_language="english",
                client_os_type=16,
                chat_mode=2,
                supports_rate_limit_response=True,
                access_token=self.refresh_token,
            ),
        )

        log("Authentication request sent")

    async def heartbeat_loop(self, interval):
        while True:
            await asyncio.sleep(interval)

            self.last_heartbeat_sent = time.monotonic()

            await self.send(
                EMsg.CLIENT_HEARTBEAT,
                pb.CMsgClientHeartBeat(send_reply=True),
            )

            log("Heartbeat sent")

    async def handle_message(self, emsg, header, body):
        if self.unified.handle_response(emsg, header, body):
            return

        if emsg == EMsg.CLIENT_LOGON_RESPONSE:
            response = pb.CMsgClientLogonResponse.FromString(body)

            if response.eresult != 1:
                raise SteamAuthenticationError(
                    response.eresult
                )

            self.session_id = header.session_id
            self.authenticated = True
            self.authenticated_at = time.monotonic()
            self.publish_state()

            interval = response.heartbeat_seconds or 30

            log("Authenticated with Steam")
            log(f"Heartbeat interval: {interval}s")

            if self.heartbeat_task is None:
                self.heartbeat_task = self.task_group.create_task(
                    self.heartbeat_loop(interval)
                )

        elif emsg == EMsg.CLIENT_HEARTBEAT:
            self.last_heartbeat_ack = time.monotonic()

            if self.last_heartbeat_sent is not None:
                latency = (
                    self.last_heartbeat_ack
                    - self.last_heartbeat_sent
                ) * 1000

                log(f"Heartbeat acknowledged: {latency:.1f}ms")

        elif emsg == EMsg.CLIENT_PLAYING_SESSION_STATE:
            state = pb.CMsgClientPlayingSessionState.FromString(body)

            self.playing_app = state.playing_app
            self.playing_blocked = state.playing_blocked
            self.publish_state()

            log(
                f"Playing state: "
                f"blocked={self.playing_blocked}, "
                f"playingApp={self.playing_app}"
            )

        elif emsg == EMsg.CLIENT_LOGGED_OFF:
            response = pb.CMsgClientLoggedOff.FromString(body)

            raise SteamAuthenticationError(
                response.eresult
            )

    def publish_state(self):
        if (
            self.on_state is not None
            and self.authenticated
            and self.playing_app is not None
        ):
            self.on_state(
                self.playing_app,
                self.playing_blocked,
            )

    async def watchdog(self):
        started = time.monotonic()

        while True:
            await asyncio.sleep(1)
            now = time.monotonic()

            if not self.authenticated:
                if now - started > 15:
                    log("Authentication timed out")
                    await self.ws.close()
                    return

            elif self.playing_app is None:
                if now - self.authenticated_at > 15:
                    log("Initial gameplay state timed out")
                    await self.ws.close()
                    return

            if self.last_received is not None:
                if now - self.last_received > 60:
                    log("Steam connection unresponsive")
                    await self.ws.close()
                    return

    async def listen(self):
        async for message in self.ws:
            if message.type == aiohttp.WSMsgType.BINARY:
                self.last_received = time.monotonic()
                for emsg, header, body in decode_messages(
                    message.data
                ):
                    await self.handle_message(emsg, header, body)

            elif message.type == aiohttp.WSMsgType.ERROR:
                raise ConnectionError("WebSocket error")

        log("WebSocket disconnected")

    async def run(self):
        timeout = aiohttp.ClientTimeout(total=15)

        async with aiohttp.ClientSession(timeout=timeout) as session:
            servers = await self.discover_servers(session)

            log(f"Discovered {len(servers)} Steam servers")

            for server in servers:
                log(f"Connecting to {server}")

                try:
                    self.ws = await session.ws_connect(
                        server,
                        max_msg_size=16 * 1024 * 1024,
                    )

                except (aiohttp.ClientError, TimeoutError):
                    log("Connection failed, trying next server")
                    continue

                log("Connected to Steam")
                break

            else:
                raise ConnectionError("No Steam servers reachable")

            try:
                async with asyncio.TaskGroup() as group:
                    self.task_group = group

                    watchdog_task = group.create_task(
                        self.watchdog()
                    )

                    try:
                        await self.login()
                        await self.listen()

                    finally:
                        watchdog_task.cancel()

                        if self.heartbeat_task is not None:
                            self.heartbeat_task.cancel()

            except ExceptionGroup as exc:
                if len(exc.exceptions) == 1:
                    raise exc.exceptions[0] from None
                raise

            finally:
                await self.ws.close()
                self.authenticated = False
                self.unified.disconnect()
                self.task_group = None
