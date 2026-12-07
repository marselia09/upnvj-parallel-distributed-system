"""Protocol acceptance tests use socketpair, no running cluster required."""
import json
import socket
import struct
import unittest
from distributed import protocol

class FragmentedSocket:
    """Deterministic TCP-style fragmentation independent of OS buffering."""
    def __init__(self, data):
        self.data = data

    def recv(self, size):
        chunk, self.data = self.data[:min(size, 2)], self.data[min(size, 2):]
        return chunk

class ProtocolAcceptanceTests(unittest.TestCase):
    def function(self, name):
        function = getattr(protocol, name, None)
        self.assertTrue(callable(function), f'TODO member 4: implement protocol.{name}')
        return function

    def message(self):
        return dict(protocol_version=1, request_id='test-1', type='GET_STATUS',
                    sender='client', payload={'text': 'nilai mahasiswa ✓'})

    def test_fragmented_frame(self):
        receive = self.function('receive_message')
        payload = json.dumps(self.message(), ensure_ascii=False).encode('utf-8')
        self.assertEqual(receive(FragmentedSocket(struct.pack('!I', len(payload)) + payload)), self.message())

    def test_recv_exact(self):
        receive = self.function('recv_exact')
        self.assertEqual(receive(FragmentedSocket(b'abcdef'), 6), b'abcdef')
        with self.assertRaises(ValueError):
            receive(FragmentedSocket(b'ab'), 3)

    def test_round_trip_and_send_framing(self):
        send = self.function('send_message')
        receive = self.function('receive_message')
        left, right = socket.socketpair()
        with left, right:
            left.settimeout(1)
            right.settimeout(1)
            send(left, self.message())
            self.assertEqual(receive(right), self.message())

    def test_send_uses_four_byte_big_endian_length(self):
        send = self.function('send_message')
        class CaptureSocket:
            data = b''
            def sendall(self, data):
                self.data += data
        capture = CaptureSocket()
        send(capture, self.message())
        self.assertGreater(len(capture.data), 4)
        self.assertEqual(struct.unpack('!I', capture.data[:4])[0], len(capture.data[4:]))
        self.assertEqual(json.loads(capture.data[4:].decode('utf-8')), self.message())

    def test_tc18_invalid_frames(self):
        receive = self.function('receive_message')
        frames = [b'', b'\x00\x00', struct.pack('!I', 0),
                  struct.pack('!I', 8 * 1024 * 1024 + 1),
                  struct.pack('!I', 3) + b'{}',
                  struct.pack('!I', 1) + b'{',
                  struct.pack('!I', 1) + b'\xff']
        for frame in frames:
            with self.subTest(frame=frame), self.assertRaises(ValueError):
                receive(FragmentedSocket(frame))
