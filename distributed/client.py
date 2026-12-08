"""Small synchronous TCP client; never opens the coordinator database."""
import socket
import time
from uuid import uuid4
from config.settings import Settings
from distributed.protocol import send_message, receive_message, ProtocolError

class RemoteError(ValueError):
    def __init__(self, code, message, retryable=False):
        super().__init__(f'{code}: {message}')
        self.code, self.retryable = code, retryable

def pagination(offset=0, limit=100):
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError('Pagination requires offset >= 0 and limit 1..1000')
    return offset, limit

class Client:
    def __init__(self, host=None, port=None, timeout=None, sender='client'):
        config = Settings()
        self.address = (host or config.host, port if port is not None else config.port)
        self.timeout = config.connection_timeout if timeout is None else timeout
        self.sender = sender

    def request(self, kind, payload=None):
        request_id = str(uuid4())
        message = dict(protocol_version=1, request_id=request_id, type=kind,
                       sender=self.sender, payload=payload or {})
        with socket.create_connection(self.address, timeout=self.timeout) as sock:
            sock.settimeout(self.timeout)
            send_message(sock, message)
            response = receive_message(sock)
        if response['request_id'] != request_id:
            raise ProtocolError('Response request_id mismatch')
        if response['type'] == 'ERROR':
            error = response['payload']
            raise RemoteError(error['code'], error['message'], error.get('retryable', False))
        if response['type'] != kind + '_RESPONSE':
            raise ProtocolError('Response type mismatch')
        return response['payload']

    def wait_job(self, job_id, timeout=120, interval=0.2):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            status = self.request('GET_JOB', {'job_id': job_id})
            if status['status'] in ('SUCCEEDED', 'FAILED', 'CANCELLED'):
                return status
            time.sleep(interval)
        raise TimeoutError(f'Job {job_id} did not finish in {timeout}s')

    def get_all_results(self, job_id):
        rows, statistics, offset = [], None, 0
        while True:
            page = self.request('GET_RESULTS', dict(job_id=job_id, offset=offset, limit=500))
            rows.extend(page['rows'])
            statistics = page['statistics']
            if len(page['rows']) < 500:
                return dict(rows=rows, statistics=statistics)
            offset += len(page['rows'])
