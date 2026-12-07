"""Bounded single-writer queue; each callback is one atomic transaction.

Callbacks must not commit, close, or return live cursors/connections.
"""
from concurrent.futures import Future
from queue import Queue
from threading import Thread, Lock
from core.database import connect, SCHEMA

class SingleWriter:
    def __init__(self, path, queue_size=128):
        if queue_size < 1:
            raise ValueError('queue_size must be positive')
        self.path = path
        self._queue = Queue(queue_size)
        self._lock = Lock()
        self._closed = False
        self._ready = Future()
        self._thread = Thread(target=self._run, name='sqlite-writer', daemon=True)
        self._thread.start()
        self._ready.result()

    def _run(self):
        try:
            db = connect(self.path)
            db.executescript(SCHEMA)
            self._ready.set_result(None)
        except Exception as exc:
            self._ready.set_exception(exc)
            return
        try:
            while True:
                item = self._queue.get()
                if item is None:
                    break
                callback, future = item
                if not future.set_running_or_notify_cancel():
                    continue
                try:
                    with db:
                        result = callback(db)
                    future.set_result(result)
                except Exception as exc:
                    future.set_exception(exc)
        finally:
            db.close()

    def submit(self, callback):
        with self._lock:
            if self._closed:
                raise RuntimeError('Writer is closed')
            future = Future()
            self._queue.put((callback, future), timeout=5)
            return future

    def close(self):
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._queue.put(None)
        self._thread.join()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
