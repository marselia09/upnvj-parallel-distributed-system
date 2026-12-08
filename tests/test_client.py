
"""Unit tests for the distributed TCP client."""

import struct
import unittest
import uuid
from unittest.mock import patch

from distributed import protocol
from distributed.client import Client, RemoteError, pagination


class FakeSocket:
    """Fake TCP socket for testing client communication."""

    def __init__(self, responder):
        self.responder = responder
        self.incoming = bytearray()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def settimeout(self, timeout):
        self.timeout = timeout

    def sendall(self, data):
        size = struct.unpack('!I', data[:4])[0]
        request = protocol.decode_json(data[4:4 + size])

        response = self.responder(request)
        raw = protocol.encode_json(response)

        self.incoming.extend(
            struct.pack('!I', len(raw)) + raw
        )

    def recv(self, size):
        if not self.incoming:
            return b''

        count = min(size, 3, len(self.incoming))
        chunk = bytes(self.incoming[:count])
        del self.incoming[:count]

        return chunk


def make_response(request, payload=None, response_type=None):
    return {
        'protocol_version': 1,
        'request_id': request['request_id'],
        'type': response_type or request['type'] + '_RESPONSE',
        'sender': 'test-server',
        'payload': {} if payload is None else payload,
    }


class ClientTests(unittest.TestCase):

    def setUp(self):
        self.client = Client(
            host='127.0.0.1',
            port=5000,
            timeout=1
        )

    # 1. Pagination validation

    def test_pagination_valid(self):
        self.assertEqual(
            pagination(0, 100),
            (0, 100)
        )

        self.assertEqual(
            pagination(20, 500),
            (20, 500)
        )

        self.assertEqual(
            pagination(0, 1000),
            (0, 1000)
        )

    def test_pagination_invalid(self):
        invalid_values = [
            (-1, 100),
            (0, 0),
            (0, 1001),
            (True, 100),
            (0, True),
            (1.5, 100),
        ]

        for offset, limit in invalid_values:
            with self.subTest(offset=offset, limit=limit):
                with self.assertRaises(ValueError):
                    pagination(offset, limit)

    # 2. Client configuration

    def test_client_rejects_invalid_configuration(self):
        with self.assertRaises(ValueError):
            Client(host='')

        with self.assertRaises(ValueError):
            Client(port=0)

        with self.assertRaises(ValueError):
            Client(timeout=0)

        with self.assertRaises(ValueError):
            Client(sender='')

    # 3. Request and UUID

    def test_request_builds_valid_envelope(self):
        requests = []

        def responder(request):
            requests.append(request)
            return make_response(request, {'ok': True})

        with patch(
            'distributed.client.socket.create_connection',
            side_effect=lambda *a, **kw: FakeSocket(responder)
        ):
            result = self.client.request(
                'GET_STATUS',
                {'detail': True}
            )

        self.assertEqual(result, {'ok': True})
        self.assertEqual(len(requests), 1)

        request = requests[0]

        self.assertEqual(request['protocol_version'], 1)
        self.assertEqual(request['type'], 'GET_STATUS')
        self.assertEqual(request['sender'], 'client')
        self.assertEqual(request['payload'], {'detail': True})

        uuid.UUID(request['request_id'])

    def test_request_generates_unique_uuid(self):
        request_ids = []

        def responder(request):
            request_ids.append(request['request_id'])
            return make_response(request)

        with patch(
            'distributed.client.socket.create_connection',
            side_effect=lambda *a, **kw: FakeSocket(responder)
        ):
            self.client.request('GET_STATUS')
            self.client.request('GET_STATUS')

        self.assertEqual(len(request_ids), 2)
        self.assertNotEqual(request_ids[0], request_ids[1])

    def test_request_rejects_non_dictionary_payload(self):
        with self.assertRaises(TypeError):
            self.client.request('GET_STATUS', [])

    def test_request_rejects_wrong_response_type(self):
        def responder(request):
            return make_response(
                request,
                response_type='WRONG_RESPONSE'
            )

        with patch(
            'distributed.client.socket.create_connection',
            side_effect=lambda *a, **kw: FakeSocket(responder)
        ):
            with self.assertRaises(protocol.ProtocolError):
                self.client.request('GET_STATUS')

    # 4. Remote error handling

    def test_remote_error_mapping(self):
        def responder(request):
            return {
                'protocol_version': 1,
                'request_id': request['request_id'],
                'type': 'ERROR',
                'sender': 'test-server',
                'payload': {
                    'code': 'BUSY',
                    'message': 'BUSY: Background queue is full',
                    'retryable': True,
                },
            }

        with patch(
            'distributed.client.socket.create_connection',
            side_effect=lambda *a, **kw: FakeSocket(responder)
        ):
            with self.assertRaises(RemoteError) as caught:
                self.client.request('SUBMIT_JOB')

        self.assertEqual(caught.exception.code, 'BUSY')
        self.assertEqual(
            caught.exception.message,
            'Background queue is full'
        )
        self.assertTrue(caught.exception.retryable)

    # 5. GET_RESULTS and pagination

    def test_get_results_uses_pagination(self):
        expected = {
            'rows': [{'nim': '001'}],
            'statistics': {'count': 1},
        }

        with patch.object(
            self.client,
            'request',
            return_value=expected
        ) as mocked:

            result = self.client.get_results(
                'job-1',
                offset=20,
                limit=50
            )

        self.assertEqual(result, expected)

        mocked.assert_called_once_with(
            'GET_RESULTS',
            {
                'job_id': 'job-1',
                'offset': 20,
                'limit': 50,
            }
        )

    def test_get_all_results_multiple_pages(self):
        pages = [
            {
                'rows': [{'nim': '001'}, {'nim': '002'}],
                'statistics': {'count': 5},
            },
            {
                'rows': [{'nim': '003'}, {'nim': '004'}],
                'statistics': {'count': 5},
            },
            {
                'rows': [{'nim': '005'}],
                'statistics': {'count': 5},
            },
        ]

        with patch.object(
            self.client,
            'get_results',
            side_effect=pages
        ) as mocked:

            result = self.client.get_all_results(
                'job-1',
                limit=2
            )

        self.assertEqual(len(result['rows']), 5)

        self.assertEqual(
            [row['nim'] for row in result['rows']],
            ['001', '002', '003', '004', '005']
        )

        self.assertEqual(
            [
                call.kwargs['offset']
                for call in mocked.call_args_list
            ],
            [0, 2, 4]
        )

    def test_get_all_results_rejects_invalid_page(self):
        with patch.object(
            self.client,
            'get_results',
            return_value=None
        ):
            with self.assertRaises(protocol.ProtocolError):
                self.client.get_all_results(
                    'job-1',
                    limit=2
                )

    # 6. Job polling

    def test_wait_job_returns_terminal_status(self):
        for status in ('SUCCEEDED', 'FAILED', 'CANCELLED'):
            with self.subTest(status=status):

                with patch.object(
                    self.client,
                    'request',
                    return_value={'status': status}
                ) as mocked:

                    result = self.client.wait_job(
                        'job-1',
                        timeout=5
                    )

                self.assertEqual(result['status'], status)

                self.assertEqual(
                    mocked.call_args.args[0],
                    'GET_JOB'
                )

    def test_wait_job_rejects_invalid_status_response(self):
        with patch.object(
            self.client,
            'request',
            return_value=[]
        ):
            with self.assertRaises(protocol.ProtocolError):
                self.client.wait_job(
                    'job-1',
                    timeout=1
                )

    def test_wait_job_timeout(self):
        with patch.object(
            self.client,
            'request',
            return_value={'status': 'RUNNING'}
        ):
            with self.assertRaises(TimeoutError):
                self.client.wait_job(
                    'job-1',
                    timeout=0.01,
                    interval=0.005
                )

    def test_wait_job_rejects_invalid_arguments(self):
        with self.assertRaises(ValueError):
            self.client.wait_job('', timeout=1)

        with self.assertRaises(ValueError):
            self.client.wait_job('job-1', timeout=0)

        with self.assertRaises(ValueError):
            self.client.wait_job('job-1', interval=0)


if __name__ == '__main__':
    unittest.main()
