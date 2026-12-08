"""Shared bounded RPC listener and bounded background executor."""
import logging
import socketserver
import threading
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from distributed.client import RemoteError
from distributed.protocol import receive_message, send_message

class BoundedExecutor:
    def __init__(self, workers=4, capacity=16):
        self.pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix='jobs')
        self.slots = threading.BoundedSemaphore(capacity)

    def submit(self, function, *args):
        if not self.slots.acquire(blocking=False):
            raise RemoteError('BUSY', 'Background queue is full', True)
        try:
            future = self.pool.submit(function, *args)
        except Exception:
            self.slots.release()
            raise
        future.add_done_callback(lambda _: self.slots.release())
        return future

    def close(self):
        self.pool.shutdown(wait=True, cancel_futures=False)

class _Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(self.server.timeout_s)
        request = None
        try:
            request = receive_message(self.request)
            payload = self.server.dispatch(request['type'], request['payload'])
            response = dict(protocol_version=1, request_id=request['request_id'],
                            type=request['type'] + '_RESPONSE', sender=self.server.identity,
                            payload=payload)
        except Exception as exc:
            if isinstance(exc, RemoteError):
                code, message, retryable = exc.code, str(exc), exc.retryable
            elif isinstance(exc, (ValueError, KeyError, TypeError)):
                code, message, retryable = 'INVALID_MESSAGE', str(exc), False
            else:
                logging.getLogger(__name__).exception('RPC handler failed')
                code, message, retryable = 'INTERNAL_ERROR', 'Internal service error', False
            response = dict(protocol_version=1, request_id=request['request_id'] if request else str(uuid4()),
                            type='ERROR', sender=self.server.identity,
                            payload=dict(code=code, message=message[:500], retryable=retryable))
        try:
            send_message(self.request, response)
        except (OSError, ValueError):
            pass

class _TCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = False
    block_on_close = True

    def process_request(self, request, address):
        if not self.connections.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except Exception:
            self.connections.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.connections.release()

class RPCServer:
    def __init__(self, address, dispatch, identity, timeout=5):
        self.server = _TCPServer(address, _Handler)
        self.server.dispatch, self.server.identity = dispatch, identity
        self.server.timeout_s = timeout
        self.server.connections = threading.BoundedSemaphore(32)
        self.address = self.server.server_address
        self.thread = None

    def start(self):
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={'poll_interval': 0.05}, daemon=True)
        self.thread.start()

    def close(self):
        if self.thread:
            self.server.shutdown()
            self.thread.join()
        self.server.server_close()
