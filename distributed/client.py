
"""Small synchronous TCP client; never opens the coordinator database."""

import math
import socket
import time
from uuid import uuid4

from config.settings import Settings
from distributed.protocol import (
    send_message,
    receive_message,
    ProtocolError,
)


class RemoteError(ValueError):
    """Error returned by the remote coordinator or worker."""

    def __init__(self, code, message, retryable=False):
        self.code = code
        self.message = str(message)

        # Prevent duplicate error-code prefixes from RPCServer.
        prefix = f'{code}: '
        if self.message.startswith(prefix):
            self.message = self.message[len(prefix):]

        self.retryable = retryable
        super().__init__(f'{code}: {self.message}')


def pagination(offset=0, limit=100):
    """Validate pagination parameters."""
    if (
        type(offset) is not int
        or offset < 0
        or type(limit) is not int
        or not 1 <= limit <= 1000
    ):
        raise ValueError(
            'Pagination requires offset >= 0 and limit 1..1000'
        )

    return offset, limit


def _positive_number(value, name):
    """Validate a positive finite number."""
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or value <= 0
    ):
        raise ValueError(
            f'{name} must be a positive finite number'
        )

    try:
        if not math.isfinite(value):
            raise ValueError(
                f'{name} must be a positive finite number'
            )
    except OverflowError as exc:
        raise ValueError(
            f'{name} must be a positive finite number'
        ) from exc

    return float(value)


class Client:
    """Synchronous TCP client."""

    def __init__(self, host=None, port=None, timeout=None, sender='client'):
        config = Settings()

        actual_host = host if host is not None else config.host
        actual_port = port if port is not None else config.port

        if not isinstance(actual_host, str) or not actual_host:
            raise ValueError('Invalid server host')

        if type(actual_port) is not int or not 1 <= actual_port <= 65535:
            raise ValueError('Invalid server port')

        if (
            not isinstance(sender, str)
            or not sender
            or len(sender) > 128
        ):
            raise ValueError('Invalid sender')

        self.address = (actual_host, actual_port)

        self.timeout = _positive_number(
            config.connection_timeout if timeout is None else timeout,
            'timeout'
        )

        self.sender = sender

    def request(self, kind, payload=None, timeout=None):
        """Send one request and receive one response."""

        if (
            not isinstance(kind, str)
            or not kind
            or len(kind) > 119
        ):
            raise ValueError('Invalid request type')

        if payload is None:
            payload = {}
        elif not isinstance(payload, dict):
            raise TypeError(
                'Request payload must be a dictionary'
            )

        request_timeout = (
            self.timeout
            if timeout is None
            else _positive_number(timeout, 'request timeout')
        )

        # Generate a unique request ID.
        request_id = str(uuid4())

        message = {
            'protocol_version': 1,
            'request_id': request_id,
            'type': kind,
            'sender': self.sender,
            'payload': payload,
        }

        # Establish TCP connection and exchange one message.
        with socket.create_connection(
            self.address,
            timeout=request_timeout
        ) as sock:

            sock.settimeout(request_timeout)

            send_message(sock, message)
            response = receive_message(sock)

        # Validate response request ID.
        if response['request_id'] != request_id:
            raise ProtocolError(
                'Response request_id mismatch'
            )

        response_type = response['type']

        # Map remote errors.
        if response_type == 'ERROR':
            error = response['payload']

            code = error.get('code')
            error_message = error.get('message')
            retryable = error.get('retryable', False)

            if (
                not isinstance(code, str)
                or not code
                or not isinstance(error_message, str)
                or type(retryable) is not bool
            ):
                raise ProtocolError(
                    'Invalid remote error response'
                )

            raise RemoteError(
                code,
                error_message,
                retryable
            )

        # Validate response type.
        if response_type != kind + '_RESPONSE':
            raise ProtocolError(
                'Response type mismatch'
            )

        return response['payload']

    def wait_job(self, job_id, timeout=120, interval=0.2):
        """Poll job status until completion or timeout."""

        if not isinstance(job_id, str) or not job_id:
            raise ValueError('Invalid job_id')

        timeout = _positive_number(timeout, 'timeout')
        interval = _positive_number(interval, 'interval')

        deadline = time.monotonic() + timeout

        while True:
            remaining = deadline - time.monotonic()

            if remaining <= 0:
                break

            try:
                status = self.request(
                    'GET_JOB',
                    {'job_id': job_id},
                    timeout=remaining,
                )

            except TimeoutError as exc:
                raise TimeoutError(
                    f'Job {job_id} did not finish in {timeout}s'
                ) from exc

            # Validate job status response.
            if (
                not isinstance(status, dict)
                or not isinstance(status.get('status'), str)
            ):
                raise ProtocolError(
                    'Invalid job status response'
                )

            # Stop polling when job reaches terminal status.
            if status['status'] in (
                'SUCCEEDED',
                'FAILED',
                'CANCELLED',
            ):
                return status

            remaining = deadline - time.monotonic()

            if remaining > 0:
                time.sleep(min(interval, remaining))

        raise TimeoutError(
            f'Job {job_id} did not finish in {timeout}s'
        )

    def get_results(self, job_id, offset=0, limit=100):
        """Retrieve one page of job results."""

        if not isinstance(job_id, str) or not job_id:
            raise ValueError('Invalid job_id')

        offset, limit = pagination(offset, limit)

        return self.request(
            'GET_RESULTS',
            {
                'job_id': job_id,
                'offset': offset,
                'limit': limit,
            },
        )

    def get_all_results(self, job_id, limit=500):
        """Retrieve and combine all result pages."""

        _, limit = pagination(0, limit)

        rows = []
        statistics = None
        offset = 0

        while True:
            page = self.get_results(
                job_id,
                offset=offset,
                limit=limit,
            )

            # Validate page structure.
            if (
                not isinstance(page, dict)
                or not isinstance(page.get('rows'), list)
            ):
                raise ProtocolError(
                    'Invalid result rows'
                )

            page_rows = page['rows']

            if len(page_rows) > limit:
                raise ProtocolError(
                    'Result page exceeds requested limit'
                )

            if 'statistics' not in page:
                raise ProtocolError(
                    'Missing result statistics'
                )

            # Collect current page.
            rows.extend(page_rows)
            statistics = page['statistics']

            # Last page contains fewer records than requested.
            if len(page_rows) < limit:
                return {
                    'rows': rows,
                    'statistics': statistics,
                }

            # Move to the next page.
            offset += len(page_rows)
