"""Coordinator TCP application boundary: one primary writer and background queue."""
import argparse
import json
import threading
import time
import signal
from dataclasses import asdict, replace
from pathlib import Path
from uuid import uuid4

from config.settings import Settings
from core.application import CoordinatorApplication, utc_now
from core.models import SyncReport
from core.validators import validate_records
from core.writer import SingleWriter
from data_management.data_service import DataService
from data_management.generator import generate_dataset
from distributed.client import Client, RemoteError, pagination
from distributed.distributed_service import DistributedService
from distributed.heartbeat import NodeRegistry
from distributed.replication import TransferReceiver, transfer_file
from distributed.scheduler import Scheduler
from distributed.server import BoundedExecutor, RPCServer
from parallel.parallel_service import ParallelService
from parallel.benchmark_service import BenchmarkService

class Coordinator:
    def __init__(self, settings=None):
        self.settings = settings or Settings()
        self.settings.storage.mkdir(parents=True, exist_ok=True)
        self.writer = SingleWriter(self.settings.storage / 'primary.db', self.settings.writer_queue_size)
        self.data = DataService(self.writer, self.settings.storage)
        self.app = CoordinatorApplication(self.writer, self.data.load_records)
        self.data.register_version = self.app.register_version
        self.registry = NodeRegistry(self.settings.offline_timeout)
        self.receiver = TransferReceiver(self.settings.storage / 'incoming')
        self.scheduler = Scheduler(self.registry, self.writer, self.receiver, self.settings)
        self.scheduler.sync_node = self.sync_node
        self.distributed = DistributedService(self.registry, self.scheduler, self.sync_node)
        # Keep application/core unchanged: the transport adapter supplies context
        # on the execution thread, never by mutating engine registrations per job.
        self.context = threading.local()
        self.app.register_engine('distributed', self._distributed_adapter)
        self.parallel = ParallelService(self.data, self.app.rules)
        self.app.register_engine('multiprocessing', self._multiprocessing_adapter)
        self.benchmarks = BenchmarkService(self.parallel, self.app, self._execute_job,
                                           self.writer, self.settings.storage)
        self.background = BoundedExecutor(4, 16)
        self.mutation_lock, self.sync_lock = threading.Lock(), threading.Lock()
        self.syncing, self.closed = set(), False
        self.writer.submit(lambda db: db.execute(
            'CREATE TABLE IF NOT EXISTS service_jobs ('
            'job_id TEXT PRIMARY KEY, mode TEXT NOT NULL, version INTEGER, '
            'status TEXT NOT NULL, created_at TEXT NOT NULL, finished_at TEXT, '
            'result_json TEXT, error TEXT)').rowcount).result()
        self.writer.submit(lambda db: db.execute(
            "UPDATE service_jobs SET status='FAILED', error='interrupted', finished_at=? "
            "WHERE status IN ('QUEUED','RUNNING')", (utc_now(),)).rowcount).result()
        self.rpc = RPCServer((self.settings.host, self.settings.port), self.dispatch,
                             'coordinator', self.settings.connection_timeout)
        self.address = self.rpc.address

    def start(self):
        self.rpc.start()

    def _distributed_adapter(self, records, rules, options):
        job_id, version = self.context.job
        return self.distributed.run(records, rules, dict(_job_id=job_id, _version=version))

    def _multiprocessing_adapter(self, records, rules, options):
        _, version = self.context.job
        return self.parallel.run_engine(version, 'multiprocessing', options.get('workers', 2))

    def _execute_job(self, job_id):
        job = self.app.get_job(job_id)
        self.context.job = (job_id, job.version)
        try:
            self.app.execute_job(job_id)
        finally:
            del self.context.job

    def close(self):
        if self.closed:
            return
        self.closed = True
        # Leave the listener alive until in-flight workers have delivered results.
        self.background.close()
        self.rpc.close()
        self.writer.close()

    def _operation(self, mode, function, version=None):
        job_id = str(uuid4())
        gate = threading.Event()
        # Reserve bounded executor space before persisting a QUEUED operation.
        def execute():
            gate.wait()
            row = self.writer.submit(lambda db: db.execute(
                'SELECT 1 FROM service_jobs WHERE job_id=?', (job_id,)).fetchone()).result()
            if row is None:
                return
            self.writer.submit(lambda db: db.execute(
                "UPDATE service_jobs SET status='RUNNING' WHERE job_id=?", (job_id,)).rowcount).result()
            try:
                result = function()
                encoded = json.dumps(result, allow_nan=False)
                self.writer.submit(lambda db: db.execute(
                    "UPDATE service_jobs SET status='SUCCEEDED', result_json=?, finished_at=? WHERE job_id=?",
                    (encoded, utc_now(), job_id)).rowcount).result()
            except Exception as exc:
                self.writer.submit(lambda db: db.execute(
                    "UPDATE service_jobs SET status='FAILED', error=?, finished_at=? WHERE job_id=?",
                    (str(exc)[:1000], utc_now(), job_id)).rowcount).result()
        self.background.submit(execute)
        try:
            self.writer.submit(lambda db: db.execute(
                'INSERT INTO service_jobs VALUES (?,?,?,?,?,NULL,NULL,NULL)',
                (job_id, mode, version, 'QUEUED', utc_now())).rowcount).result()
        finally:
            gate.set()
        return {'job_id': job_id}

    def _generate(self, count, seed):
        if count != 2500 or type(count) is not int:
            raise ValueError('Main dataset requires 2500 records; use benchmark generator for optional scales')
        records = generate_dataset(count, seed)
        with self.mutation_lock:
            self.data.replace_all(records)
            return asdict(self.data.publish_snapshot(seed))

    def _versions(self):
        return self.writer.submit(lambda db: [dict(row) for row in db.execute(
            'SELECT version,seed,record_count,sha256,created_at FROM dataset_versions ORDER BY version')]).result()

    def _manifest(self, version):
        if type(version) is not int or version < 1:
            raise ValueError('version must be a positive integer')
        manifest = next((item for item in self._versions() if item['version'] == version), None)
        if manifest is None:
            raise ValueError(f'Dataset version {version} does not exist')
        return manifest

    def sync_node(self, node_id, version):
        node = self.registry.get(node_id)
        if node['status'] != 'ONLINE':
            raise RemoteError('NODE_OFFLINE', f'Worker {node_id} is offline', True)
        row = self.writer.submit(lambda db: db.execute(
            'SELECT record_count FROM dataset_versions WHERE version=?', (version,)).fetchone()).result()
        if row is None:
            raise KeyError('Unknown dataset version')
        checksum, status, error = None, 'FAILED', None
        try:
            if not self.data.verify_snapshot(version):
                raise ValueError('Primary snapshot checksum mismatch')
            client = Client(node['host'], node['port'], self.settings.connection_timeout, 'coordinator')
            transfer_file(client, self.data.snapshot_path(version), dict(kind='snapshot', version=version,
                                                                       record_count=row[0]))
            checksum = client.request('PEER_STATUS')['checksums'][str(version)]
            expected = self.writer.submit(lambda db: db.execute(
                'SELECT sha256 FROM dataset_versions WHERE version=?', (version,)).fetchone()[0]).result()
            if checksum != expected:
                raise ValueError('Replica checksum ACK mismatch')
            self.registry.synced(node_id, version)
            status = 'SYNCED'
            return asdict(SyncReport(node_id, version, status, checksum))
        except Exception as exc:
            error = str(exc)[:500]
            raise
        finally:
            self.writer.submit(lambda db: db.execute(
                'INSERT INTO replication_logs (node_id,version,status,checksum,created_at,error) VALUES (?,?,?,?,?,?)',
                (node_id, version, status, checksum, utc_now(), error)).rowcount).result()

    def _sync(self, version, node_ids=None):
        ids = node_ids if node_ids is not None else [node['node_id'] for node in self.registry.eligible()]
        if not ids:
            raise ValueError('No online workers to synchronize')
        return {'nodes': [self.sync_node(node_id, version) for node_id in ids]}

    def _node(self, payload):
        node = self.registry.register(payload)
        self.writer.submit(lambda db: db.execute(
            'INSERT INTO nodes VALUES (?,?,?,?,?,?) ON CONFLICT(node_id) DO UPDATE SET '
            'host=excluded.host,port=excluded.port,last_seen=excluded.last_seen,status=excluded.status,'
            'available_versions_json=excluded.available_versions_json',
            (node['node_id'], node['host'], node['port'], node['last_seen'], node['status'],
             json.dumps(node['versions']))).rowcount).result()
        versions = self._versions()
        if not self.closed and versions and versions[-1]['version'] not in node['versions']:
            key = (node['node_id'], versions[-1]['version'])
            with self.sync_lock:
                if key not in self.syncing:
                    self.syncing.add(key)
                    def synchronize():
                        try:
                            self.sync_node(*key)
                        except (OSError, ValueError, KeyError):
                            pass
                        finally:
                            with self.sync_lock:
                                self.syncing.discard(key)
                    try:
                        self.background.submit(synchronize)
                    except RemoteError:
                        self.syncing.discard(key)
        return {'registered': True}

    def dispatch(self, kind, payload):
        if self.closed and kind not in ('TASK_RESULT', 'TASK_ERROR', 'TRANSFER_BEGIN',
                                       'TRANSFER_CHUNK', 'TRANSFER_END', 'HEARTBEAT'):
            raise RemoteError('SHUTTING_DOWN', 'Coordinator is shutting down', True)
        if kind in ('REGISTER_NODE', 'HEARTBEAT'):
            return self._node(payload)
        if kind == 'GET_STATUS':
            logs = self.writer.submit(lambda db: [dict(row) for row in db.execute(
                'SELECT * FROM replication_logs ORDER BY id DESC LIMIT 100')]).result()
            return dict(nodes=self.registry.all(), versions=self._versions(), replication=logs,
                        rules=asdict(self.app.rules), rules_hash=self.app.rules.rules_hash,
                        modes=['sequential', 'multiprocessing', 'distributed'])
        if kind == 'GENERATE_DATA':
            return self._operation('generate', lambda: self._generate(payload.get('record_count', 2500), payload.get('seed', 42)))
        if kind == 'SYNC_REQUEST':
            self._manifest(payload['version'])
            return self._operation('sync', lambda: self._sync(payload['version'], payload.get('node_ids')), payload['version'])
        if kind == 'SUBMIT_JOB':
            self._manifest(payload['version'])
            # Reserve queue before submit; deferred callable receives the committed job ID.
            gate, state = threading.Event(), {}
            def execute():
                gate.wait()
                if 'job_id' in state:
                    self._execute_job(state['job_id'])
            self.background.submit(execute)
            try:
                state['job_id'] = self.app.submit_job(payload['version'], payload['mode'], payload.get('options', {}))
            finally:
                gate.set()
            return state
        if kind == 'GET_JOB':
            job_id = payload['job_id']
            row = self.writer.submit(lambda db: db.execute(
                'SELECT * FROM service_jobs WHERE job_id=?', (job_id,)).fetchone()).result()
            if row is not None:
                return dict(job_id=job_id, mode=row['mode'], kind='operation',
                            status=row['status'], version=row['version'], error=row['error'],
                            progress=float(row['status'] == 'SUCCEEDED'), result_available=row['status'] == 'SUCCEEDED',
                            result=json.loads(row['result_json']) if row['result_json'] else None)
            result = asdict(self.app.get_job(job_id))
            result['mode'] = self.writer.submit(lambda db: db.execute(
                'SELECT mode FROM jobs WHERE job_id=?', (job_id,)).fetchone()[0]).result()
            result['kind'], result['options'] = 'processing', self.app.get_options(job_id)
            result['tasks'] = self.scheduler.task_status(job_id)
            return result
        if kind == 'GET_JOBS':
            offset, limit = pagination(payload.get('offset', 0), payload.get('limit', 100))
            def history(db):
                total = db.execute('SELECT (SELECT COUNT(*) FROM jobs)+(SELECT COUNT(*) FROM service_jobs)').fetchone()[0]
                rows = db.execute("SELECT job_id,mode,version,status,created_at,finished_at,error,'processing' AS kind FROM jobs "
                    "UNION ALL SELECT job_id,mode,version,status,created_at,finished_at,error,'operation' AS kind FROM service_jobs "
                    'ORDER BY created_at DESC LIMIT ? OFFSET ?', (limit, offset)).fetchall()
                return dict(rows=[dict(row) for row in rows], total=total)
            return self.writer.submit(history).result()
        if kind == 'GET_RESULTS':
            return self.app.get_results(payload['job_id'], *pagination(payload.get('offset', 0), payload.get('limit', 100)))
        if kind == 'DATA_QUERY':
            offset, limit = pagination(payload.get('offset', 0), payload.get('limit', 100))
            records = self.data.load_records(payload['version'])
            filters = payload.get('filters', {})
            if set(filters) - {'program_studi', 'nim', 'kode_mk'}:
                raise ValueError('Unsupported data filter')
            records = [record for record in records if all(getattr(record, key) == value for key, value in filters.items())]
            return dict(rows=[asdict(record) for record in records[offset:offset + limit]], total=len(records))
        if kind == 'VALIDATE_DATA':
            return asdict(validate_records(self.data.load_records(payload['version'])))
        if kind == 'DATA_MUTATION':
            if payload.get('operation') != 'update_grade' or payload.get('entity') != 'grades':
                raise ValueError('Supported mutation: update_grade on grades')
            def mutate():
                with self.mutation_lock:
                    if 'version' in payload and payload['version'] != self._versions()[-1]['version']:
                        raise ValueError('VERSION_MISMATCH: edit the latest snapshot version')
                    values = payload['data']
                    self.data.update_grade(values['student_id'], values['kode_mk'], values['nilai'])
                    return asdict(self.data.publish_snapshot())
            return self._operation('mutation', mutate)
        if kind == 'RUN_BENCHMARK':
            manifest = self._manifest(payload['version'])
            workers, repeats = payload.get('workers', [2, 4, 8]), payload.get('repeats', 5)
            include_distributed = payload.get('include_distributed', False)
            if (not isinstance(workers, list) or not 1 <= len(workers) <= 8 or
                    any(type(count) is not int or not 1 <= count <= 64 for count in workers) or
                    len(set(workers)) != len(workers)):
                raise ValueError('workers must be 1..8 distinct integer pool sizes, each 1..64')
            if type(repeats) is not int or not 1 <= repeats <= 20:
                raise ValueError('repeats must be an integer 1..20')
            if type(include_distributed) is not bool:
                raise ValueError('include_distributed must be boolean')
            return self._operation('benchmark', lambda: self.benchmarks.run(
                manifest, workers, repeats, include_distributed), manifest['version'])
        if kind in ('TASK_RESULT', 'TASK_ERROR'):
            return self.scheduler.accept(payload, kind == 'TASK_ERROR')
        if kind == 'TRANSFER_BEGIN':
            if payload.get('kind') != 'result':
                raise ValueError('Coordinator accepts task result transfers only')
            return self.receiver.begin(payload)
        if kind == 'TRANSFER_CHUNK':
            return self.receiver.chunk(payload)
        if kind == 'TRANSFER_END':
            return self.receiver.end(payload)
        raise ValueError(f'Unknown coordinator request {kind}')

def main():
    signal.signal(signal.SIGINT, signal.default_int_handler)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    parser = argparse.ArgumentParser(description='Academic processing coordinator')
    parser.add_argument('--host', default=Settings().host)
    parser.add_argument('--port', type=int, default=Settings().port)
    parser.add_argument('--storage', type=Path, default=Settings().storage)
    args = parser.parse_args()
    coordinator = Coordinator(replace(Settings(), host=args.host, port=args.port, storage=args.storage))
    coordinator.start()
    print(f'Coordinator listening on {coordinator.address}', flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        coordinator.close()

if __name__ == '__main__':
    main()
