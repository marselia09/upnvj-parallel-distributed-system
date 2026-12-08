"""Version 1: bounded length-prefixed UTF-8 JSON, one response per connection."""
import json
import struct
import math
from config.settings import Settings

MAX_FRAME = Settings().max_frame_bytes

class ProtocolError(ValueError):
    pass

def recv_exact(sock, size):
    if type(size) is not int or size < 0:
        raise ProtocolError('Invalid receive size')
    chunks = bytearray()
    while len(chunks) < size:
        block = sock.recv(size - len(chunks))
        if not block:
            raise ProtocolError('Premature EOF')
        chunks.extend(block)
    return bytes(chunks)

def encode_json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False,
                      separators=(',', ':')).encode('utf-8')

def decode_json(raw):
    def invalid(value):
        raise ProtocolError(f'Non-finite JSON number: {value}')
    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            raise ProtocolError('Non-finite JSON float')
        return number
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ProtocolError('Duplicate JSON key')
            result[key] = value
        return result
    try:
        return json.loads(raw.decode('utf-8'), parse_constant=invalid,
                          parse_float=finite_float, object_pairs_hook=unique_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ProtocolError('Invalid UTF-8/JSON') from exc

def validate_envelope(message):
    if not isinstance(message, dict):
        raise ProtocolError('Envelope must be an object')
    if type(message.get('protocol_version')) is not int or message['protocol_version'] != 1:
        raise ProtocolError('Unsupported protocol version')
    for key in ('request_id', 'type', 'sender'):
        if not isinstance(message.get(key), str) or not message[key] or len(message[key]) > 128:
            raise ProtocolError(f'Invalid {key}')
    if not isinstance(message.get('payload'), dict):
        raise ProtocolError('Payload must be an object')
    return message

def send_message(sock, message):
    validate_envelope(message)
    raw = encode_json(message)
    if not 0 < len(raw) <= MAX_FRAME:
        raise ProtocolError('Frame exceeds 8 MiB')
    sock.sendall(struct.pack('!I', len(raw)) + raw)

def receive_message(sock):
    size = struct.unpack('!I', recv_exact(sock, 4))[0]
    if not 0 < size <= MAX_FRAME:
        raise ProtocolError('Frame length must be 1..8 MiB')
    return validate_envelope(decode_json(recv_exact(sock, size)))
