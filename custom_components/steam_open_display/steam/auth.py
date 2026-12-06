import asyncio
import secrets
import struct
import time

import aiohttp
from . import steam_pb2 as pb

from .client import DIRECTORY_URL, log
from .protocol import (
    PROTO_MASK,
    PROTOCOL_VERSION,
    EMsg,
    decode_messages,
)


SERVICE_METHOD_REQUEST = 9804
REQUEST_TIMEOUT = 10
LOGIN_TIMEOUT = 120


class AuthenticationError(Exception):
    pass


class SteamAuthenticator:
    def __init__(self, session):
        self.session = session
        self.ws = None

    async def connect(self):
        async with self.session.get(
            DIRECTORY_URL,
            params={
                "cellid": 0,
                "cmtype": "websockets",
                "maxcount": 10,
            },
        ) as response:
            response.raise_for_status()
            data = await response.json()

        for server in data["response"]["serverlist"]:
            endpoint = server["endpoint"]
            log(f"Connecting to {endpoint}")

            try:
                self.ws = await self.session.ws_connect(
                    f"wss://{endpoint}/cmsocket/",
                    max_msg_size=16 * 1024 * 1024,
                )
                break

            except (aiohttp.ClientError, TimeoutError):
                continue

        else:
            raise ConnectionError("No Steam servers reachable")

        await self.send(
            EMsg.CLIENT_HELLO,
            pb.CMsgProtoBufHeader(
                steam_id=0,
                session_id=0,
            ),
            pb.CMsgClientHello(
                protocol_version=PROTOCOL_VERSION,
            ),
        )

        log("Connected to Steam authentication server")

    async def send(self, emsg, header, body):
        header_data = header.SerializeToString()

        packet = (
            struct.pack(
                "<II",
                int(emsg) | PROTO_MASK,
                len(header_data),
            )
            + header_data
            + body.SerializeToString()
        )

        await self.ws.send_bytes(packet)

    async def request(self, method, body, response_type):
        job_id = secrets.randbits(63) or 1

        header = pb.CMsgProtoBufHeader(
            steam_id=0,
            session_id=0,
            jobid_source=job_id,
            target_job_name=f"Authentication.{method}#1",
            realm=1,
        )

        await self.send(
            SERVICE_METHOD_REQUEST,
            header,
            body,
        )

        async with asyncio.timeout(REQUEST_TIMEOUT):
            while True:
                message = await self.ws.receive()

                if message.type != aiohttp.WSMsgType.BINARY:
                    if message.type in (
                        aiohttp.WSMsgType.CLOSE,
                        aiohttp.WSMsgType.CLOSED,
                        aiohttp.WSMsgType.ERROR,
                    ):
                        raise ConnectionError(
                            "Authentication connection closed"
                        )
                    continue

                for emsg, header, payload in decode_messages(
                    message.data
                ):
                    if emsg == EMsg.CLIENT_LOGON_RESPONSE:
                        result = pb.CMsgClientLogonResponse.FromString(
                            payload
                        )
                        raise AuthenticationError(
                            f"CM rejected request: {result.eresult}"
                        )

                    if header.jobid_target != job_id:
                        continue

                    if header.eresult != 1:
                        raise AuthenticationError(
                            f"{method} failed: "
                            f"EResult={header.eresult}"
                        )

                    return response_type.FromString(payload)

    async def begin(self):
        response = await self.request(
            "BeginAuthSessionViaQR",
            pb.CAuthentication_BeginAuthSessionViaQR_Request(
                device_details=pb.CAuthentication_DeviceDetails(
                    device_friendly_name="Steam Open Display",
                    platform_type=pb.PLATFORM_STEAM_CLIENT,
                )
            ),
            pb.CAuthentication_BeginAuthSessionViaQR_Response,
        )

        if not (
            response.client_id
            and response.request_id
            and response.challenge_url
        ):
            raise AuthenticationError(
                "Incomplete QR authentication response"
            )

        self.client_id = response.client_id
        self.request_id = response.request_id
        self.challenge_url = response.challenge_url
        self.interval = max(1.0, response.interval)
        self.deadline = time.monotonic() + LOGIN_TIMEOUT
        self.next_poll = time.monotonic() + self.interval

        return self.challenge_url

    async def poll_once(self):
        remaining = self.deadline - time.monotonic()

        if remaining <= 0:
            raise TimeoutError("QR authentication expired")

        wait = max(0.0, self.next_poll - time.monotonic())

        async with asyncio.timeout(remaining):
            await asyncio.sleep(wait)

            result = await self.request(
                "PollAuthSessionStatus",
                pb.CAuthentication_PollAuthSessionStatus_Request(
                    client_id=self.client_id,
                    request_id=self.request_id,
                ),
                pb.CAuthentication_PollAuthSessionStatus_Response,
            )

        self.next_poll = time.monotonic() + self.interval

        if result.new_client_id:
            self.client_id = result.new_client_id

        if result.new_challenge_url:
            self.challenge_url = result.new_challenge_url

        return result.refresh_token or None

    async def begin(self):
        response = await self.request(
            "BeginAuthSessionViaQR",
            pb.CAuthentication_BeginAuthSessionViaQR_Request(
                device_details=pb.CAuthentication_DeviceDetails(
                    device_friendly_name="Steam Open Display",
                    platform_type=pb.PLATFORM_STEAM_CLIENT,
                )
            ),
            pb.CAuthentication_BeginAuthSessionViaQR_Response,
        )

        if not (
            response.client_id
            and response.request_id
            and response.challenge_url
        ):
            raise AuthenticationError(
                "Incomplete QR authentication response"
            )

        self.client_id = response.client_id
        self.request_id = response.request_id
        self.challenge_url = response.challenge_url
        self.interval = max(1.0, response.interval)
        self.deadline = time.monotonic() + LOGIN_TIMEOUT
        self.next_poll = time.monotonic() + self.interval

        return self.challenge_url

    async def poll_once(self):
        remaining = self.deadline - time.monotonic()

        if remaining <= 0:
            raise TimeoutError("QR authentication expired")

        wait = max(0.0, self.next_poll - time.monotonic())

        async with asyncio.timeout(remaining):
            await asyncio.sleep(wait)

            result = await self.request(
                "PollAuthSessionStatus",
                pb.CAuthentication_PollAuthSessionStatus_Request(
                    client_id=self.client_id,
                    request_id=self.request_id,
                ),
                pb.CAuthentication_PollAuthSessionStatus_Response,
            )

        self.next_poll = time.monotonic() + self.interval

        if result.new_client_id:
            self.client_id = result.new_client_id

        if result.new_challenge_url:
            self.challenge_url = result.new_challenge_url

        return result.refresh_token or None

    async def authenticate(self, on_qr):
        url = await self.begin()
        on_qr(url)

        while True:
            token = await self.poll_once()

            if token:
                return token

            if self.challenge_url != url:
                url = self.challenge_url
                on_qr(url)

    async def close(self):
        if self.ws is not None:
            await self.ws.close()
