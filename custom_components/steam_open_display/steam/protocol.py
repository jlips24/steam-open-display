import gzip
import struct
from enum import IntEnum

from . import steam_pb2 as pb

PROTO_MASK = 0x80000000
PROTOCOL_VERSION = 65580


class EMsg(IntEnum):
    MULTI = 1
    SERVICE_METHOD = 146
    SERVICE_METHOD_RESPONSE = 147
    SERVICE_METHOD_CALL_FROM_CLIENT = 151
    SERVICE_METHOD_SEND_TO_CLIENT = 152
    CLIENT_STATS_UPDATED = 5467
    CLIENT_HEARTBEAT = 703
    CLIENT_LOGON_RESPONSE = 751
    CLIENT_LOGGED_OFF = 757
    CLIENT_LOGON = 5514
    CLIENT_PLAYING_SESSION_STATE = 9600
    CLIENT_HELLO = 9805


def encode_message(
    emsg,
    body,
    steam_id=0,
    session_id=0,
    *,
    jobid_source=None,
    jobid_target=None,
    target_job_name=None,
):
    header = pb.CMsgProtoBufHeader()

    if steam_id:
        header.steam_id = steam_id

    if session_id:
        header.session_id = session_id

    if jobid_source is not None:
        header.jobid_source = jobid_source

    if jobid_target is not None:
        header.jobid_target = jobid_target

    if target_job_name is not None:
        header.target_job_name = target_job_name

    header_data = header.SerializeToString()
    body_data = body.SerializeToString()

    return (
        struct.pack("<II", int(emsg) | PROTO_MASK, len(header_data))
        + header_data
        + body_data
    )


def decode_messages(data):
    if len(data) < 4:
        raise ValueError("Incomplete Steam message")

    raw_emsg = struct.unpack_from("<I", data)[0]

    if not raw_emsg & PROTO_MASK:
        return

    if len(data) < 8:
        raise ValueError("Incomplete protobuf header")

    emsg = raw_emsg & ~PROTO_MASK
    header_size = struct.unpack_from("<I", data, 4)[0]
    body_offset = 8 + header_size

    if body_offset > len(data):
        raise ValueError("Invalid protobuf header length")

    header = pb.CMsgProtoBufHeader.FromString(
        data[8:body_offset]
    )

    body = data[body_offset:]

    if emsg == EMsg.MULTI:
        multi = pb.CMsgMulti.FromString(body)
        payload = multi.message_body

        if multi.size_unzipped:
            payload = gzip.decompress(payload)

            if len(payload) != multi.size_unzipped:
                raise ValueError("Invalid decompressed message size")

        offset = 0

        while offset < len(payload):
            if len(payload) - offset < 4:
                raise ValueError("Incomplete bundled message")

            size = struct.unpack_from("<I", payload, offset)[0]
            offset += 4

            if size < 4 or offset + size > len(payload):
                raise ValueError("Invalid bundled message size")

            yield from decode_messages(
                payload[offset:offset + size]
            )

            offset += size

        return

    yield emsg, header, body
