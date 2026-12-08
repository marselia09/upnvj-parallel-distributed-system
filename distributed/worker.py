"""TCP worker: verified local snapshots, quick ACK, asynchronous result callback."""
import argparse
import sqlite3
import threading
import time
import signal
from dataclasses import asdict
from contextlib import closing
from pathlib import Path

from config.settings import Settings, load_rules
from core.grade_processor import process_partition
from core.models import GradeRecord
from data_management.data_service import RECORDS_SQL
from distributed.client import Client, RemoteError
from distributed.protocol import encode_json
from distributed.replication import TransferReceiver, transfer_file, file_hash
from distributed.server import RPCServer, BoundedExecutor

class Worker:
    def __init__(self, node_id, host, port, coordinator, storage, settings=None):
        self.settings = settings or Settings()
        self.node_id, self.storage = str(node_id), Path(storage)
        self.storage.mkdir(parents=True, exist_ok=True)
        self.receiver = TransferReceiver(self.storage / 'replicas')
        self.outgoing = self.storage / 'outgoing'
        self.outgoing.mkdir(exist_ok=True)
        self.rules = load_rules()
        self.client = Client(*coordinator, timeout=self.settings.connection_timeout, sender=self.node_id)
        self.executor = BoundedExecutor(workers=2, capacity=4)
        self.lock, self.stop = threading.RLock(), threading.Event()
        self.active, self.completed, self.digests = set(), set(), {}
        self.rpc = RPCServer((host, port), self.dispatch, self.node_id, self.settings.connection_timeout)
        self.address, self.closed = self.rpc.address, False

    def versions(self):
        return sorted(int(path.stem.removeprefix('dataset_v'))
                      for path in self.receiver.root.glob('dataset_v*.db')
                      if path.stem.removeprefix('dataset_v').isdigit())

    def status(self):
        versions = self.versions()
        with self.lock:
            active = [key[0] for key in self.active]
        return dict(node_id=self.node_id, host=self.address[0], port=self.address[1],
                    versions=versions, active_tasks=active, status='ONLINE',
                    checksums={str(v): file_hash(self.replica(v)) for v in versions})

    def replica(self, version):
        if type(version) is not int or version < 1:
            raise ValueError('Invalid snapshot version')
        return self.receiver.root / f'dataset_v{version}.db'

    def start(self):
        self.rpc.start()
        try:
            self.client.request('REGISTER_NODE', self.status())
        except Exception:
            self.rpc.close()
            self.executor.close()
            raise
        self.thread = threading.Thread(target=self._heartbeat, daemon=True)
        self.thread.start()

    def _heartbeat(self):
        while not self.stop.wait(self.settings.heartbeat_interval):
            try:
                self.client.request('HEARTBEAT', self.status())
            except (OSError, ValueError):
                # HEARTBEAT carries full registration: reconnect repairs registry after restart.
                pass

    def dispatch(self, kind, payload):
        if kind == 'PEER_STATUS':
            return self.status()
        if kind == 'CHECK_PEER':
            return Client(payload['host'], payload['port'], self.settings.connection_timeout,
                          sender=self.node_id).request('PEER_STATUS', {'node_id': self.node_id})
        if kind == 'TRANSFER_BEGIN':
            if payload.get('kind') != 'snapshot':
                raise ValueError('Worker accepts snapshot transfers only')
            return self.receiver.begin(payload)
        if kind == 'TRANSFER_CHUNK':
            return self.receiver.chunk(payload)
        if kind == 'TRANSFER_END':
            return self.receiver.end(payload)
        if kind != 'PROCESS_TASK':
            raise ValueError(f'Unsupported worker request {kind}')
        version = payload['version'] if 'version' in payload else payload['dataset_version']
        path = self.replica(version)
        if not path.exists():
            raise RemoteError('VERSION_MISMATCH', 'Sync snapshot before retry', True)
        if payload['rules_hash'] != self.rules.rules_hash:
            raise RemoteError('RULES_MISMATCH', 'Worker rules differ')
        ids = payload['student_ids']
        if not isinstance(ids, list) or not ids or len(ids) > 5000 or any(type(i) is not int or i < 1 for i in ids):
            raise ValueError('Invalid student partition')
        if len(set(ids)) != len(ids) or type(payload['attempt']) is not int or not 1 <= payload['attempt'] <= 3:
            raise ValueError('Invalid attempt or duplicate student IDs')
        task_id = payload['task_id']
        from uuid import UUID
        UUID(task_id)
        key = (task_id, payload['attempt'])
        with self.lock:
            if key in self.active or key in self.completed:
                return {'accepted': False, 'duplicate': True}
            self.active.add(key)
            try:
                self.executor.submit(self._process, dict(payload, version=version))
            except Exception:
                self.active.remove(key)
                raise
        return {'accepted': True}

    def _process(self, task):
        key, path = (task['task_id'], task['attempt']), self.replica(task['version'])
        output = self.outgoing / f"{task['task_id']}_{task['attempt']}.json"
        try:
            ids = task['student_ids']
            with closing(sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro', uri=True)) as db:
                manifest = db.execute('SELECT version FROM snapshot_manifest').fetchone()
                if not manifest or manifest[0] != task['version']:
                    raise ValueError('VERSION_MISMATCH')
                rows = db.execute(RECORDS_SQL + f" WHERE g.student_id IN ({','.join('?' for _ in ids)}) ORDER BY g.id", ids).fetchall()
            records = [GradeRecord(*row) for row in rows]
            if {r.student_id for r in records} != set(ids):
                raise ValueError('Missing students in replica')
            result = process_partition(records, self.rules)
            output.write_bytes(encode_json(asdict(result)))
            transfer_id = transfer_file(self.client, output, dict(kind='result', task_id=task['task_id'],
                                                                 attempt=task['attempt']))
            callback = dict(task_id=task['task_id'], attempt=task['attempt'],
                            node_id=self.node_id, transfer_id=transfer_id)
            for retry in range(3):
                try:
                    self.client.request('TASK_RESULT', callback)
                    break
                except (OSError, ValueError):
                    if retry == 2:
                        raise
                    time.sleep(0.1)
        except Exception as exc:
            try:
                self.client.request('TASK_ERROR', dict(task_id=task['task_id'], attempt=task['attempt'],
                                    node_id=self.node_id, error=str(exc)[:500]))
            except (OSError, ValueError):
                pass
        finally:
            output.unlink(missing_ok=True)
            with self.lock:
                self.active.discard(key)
                self.completed.add(key)
                if len(self.completed) > 10000:
                    self.completed.clear()

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.stop.set()
        if hasattr(self, 'thread'):
            self.thread.join()
        self.executor.close()
        self.rpc.close()

def main():
    signal.signal(signal.SIGINT, signal.default_int_handler)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    parser = argparse.ArgumentParser(description='Read-only academic replica worker')
    parser.add_argument('--node-id', required=True)
    parser.add_argument('--host', default=Settings().host)
    parser.add_argument('--port', type=int, required=True)
    parser.add_argument('--coordinator-host', default=Settings().host)
    parser.add_argument('--coordinator-port', type=int, default=Settings().port)
    parser.add_argument('--storage', type=Path)
    args = parser.parse_args()
    if not args.node_id.isalnum():
        parser.error('node-id must be alphanumeric')
    worker = Worker(args.node_id, args.host, args.port, (args.coordinator_host, args.coordinator_port),
                    args.storage or Settings().storage / 'replicas' / f'node_{args.node_id}')
    worker.start()
    print(f'Worker {args.node_id} listening on {worker.address}', flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        worker.close()

if __name__ == '__main__':
    main()
