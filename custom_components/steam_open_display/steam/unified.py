import asyncio
import logging
import secrets

from .protocol import EMsg, encode_message


_LOGGER = logging.getLogger(__name__)


class SteamRequestError(Exception):
    def __init__(self, method, result):
        self.method = method
        self.result = result
        super().__init__(f"{method}: EResult={result}")


class UnifiedDispatcher:
    def __init__(self, client):
        self.client = client
        self.pending = {}
        self.next_job_id = secrets.randbits(62)

    async def request(
        self,
        method,
        request,
        response_type,
        timeout=15,
    ):
        if not self.client.authenticated:
            raise ConnectionError("Steam is not authenticated")

        self.next_job_id += 1
        job_id = self.next_job_id

        future = asyncio.get_running_loop().create_future()
        self.pending[job_id] = future

        try:
            packet = encode_message(
                EMsg.SERVICE_METHOD_CALL_FROM_CLIENT,
                request,
                steam_id=self.client.steam_id,
                session_id=self.client.session_id,
                jobid_source=job_id,
                jobid_target=0xFFFFFFFFFFFFFFFF,
                target_job_name=method,
            )

            _LOGGER.debug("Steam request: %s", method)

            async with asyncio.timeout(timeout):
                await self.client.ws.send_bytes(packet)
                header, body = await future

            if header.eresult != 1:
                raise SteamRequestError(method, header.eresult)

            return response_type.FromString(body)

        finally:
            self.pending.pop(job_id, None)

            if not future.done():
                future.cancel()
            elif not future.cancelled():
                future.exception()

    def handle_response(self, emsg, header, body):
        if emsg != EMsg.SERVICE_METHOD_RESPONSE:
            return False

        future = self.pending.get(header.jobid_target)

        if future is not None and not future.done():
            future.set_result((header, body))
            return True

        return False

    def disconnect(self):
        for future in self.pending.values():
            if not future.done():
                future.set_exception(
                    ConnectionError("Steam disconnected")
                )

        self.pending.clear()
