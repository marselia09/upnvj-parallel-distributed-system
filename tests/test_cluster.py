"""Real TCP integration with three independently listening workers."""
import tempfile
import time
import unittest
from pathlib import Path
from dataclasses import replace

from config.settings import Settings
from distributed.coordinator import Coordinator
from distributed.worker import Worker
from distributed.client import Client, RemoteError


class ClusterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.settings = replace(Settings(), storage=self.root, port=0,
                                heartbeat_interval=0.1, offline_timeout=0.5,
                                task_timeout=0.7, connection_timeout=1)
        self.coordinator = Coordinator(self.settings)
        self.coordinator.start()
        self.addCleanup(self.coordinator.close)
        self.client = Client(*self.coordinator.address, timeout=2)
        self.workers = []
        for number in range(3):
            worker = Worker(str(number + 1), '127.0.0.1', 0,
                            self.coordinator.address, self.root / f'node_{number + 1}',
                            self.settings)
            worker.start()
            self.workers.append(worker)
            self.addCleanup(worker.close)

    def wait(self, job_id):
        return self.client.wait_job(job_id, timeout=20, interval=0.03)

    def prepare(self):
        generated = self.wait(self.client.request('GENERATE_DATA', {'record_count': 2500, 'seed': 42})['job_id'])
        self.assertEqual(generated['status'], 'SUCCEEDED', generated)
        version = generated['result']['version']
        synced = self.wait(self.client.request('SYNC_REQUEST', {'version': version})['job_id'])
        self.assertEqual(synced['status'], 'SUCCEEDED', synced)
        self.assertEqual(len(synced['result']['nodes']), 3)
        return version

    def test_three_nodes_sync_process_and_peer(self):
        version = self.prepare()
        self.assertEqual(len(self.client.request('GET_STATUS')['nodes']), 3)
        results = []
        for mode in ('sequential', 'distributed'):
            job = self.client.request('SUBMIT_JOB', dict(version=version, mode=mode, options={}))['job_id']
            status = self.wait(job)
            self.assertEqual(status['status'], 'SUCCEEDED', status)
            results.append(self.client.get_all_results(job))
            if mode == 'distributed':
                tasks = self.coordinator.scheduler.task_status(job)
                self.assertEqual({t['node_id'] for t in tasks}, {'1', '2', '3'})
                task = tasks[0]
                ack = self.client.request('TASK_RESULT', dict(task_id=task['task_id'],
                                          attempt=task['attempt'], node_id=task['node_id'], result={}))
                self.assertFalse(ack['accepted'])
        self.assertEqual(len(results[0]['rows']), 500)
        self.assertEqual(results[0]['rows'], results[1]['rows'])
        self.assertEqual(results[1]['statistics']['record_count'], 2500)
        peer = Client(*self.workers[0].address).request('PEER_STATUS')
        self.assertEqual(peer['versions'], [version])
        with self.assertRaises(RemoteError) as caught:
            Client(*self.workers[0].address).request('PROCESS_TASK', dict(
                task_id='invalid', job_id='x', attempt=1, version=999,
                rules_hash=self.coordinator.app.rules.rules_hash, student_ids=[1]))
        self.assertEqual(caught.exception.code, 'VERSION_MISMATCH')

    def test_offline_reassignment_and_no_worker_failure(self):
        version = self.prepare()
        # A listener dies before the registry timeout: dispatch must retry elsewhere.
        self.workers[0].close()
        job = self.client.request('SUBMIT_JOB', dict(version=version, mode='distributed', options={}))['job_id']
        self.assertEqual(self.wait(job)['status'], 'SUCCEEDED')
        for worker in self.workers[1:]:
            worker.close()
        time.sleep(0.7)
        job = self.client.request('SUBMIT_JOB', dict(version=version, mode='distributed', options={}))['job_id']
        self.assertEqual(self.wait(job)['status'], 'FAILED')

    def test_invalid_frame_server_survives_and_unknown_request(self):
        import socket
        import struct
        with socket.create_connection(self.coordinator.address, timeout=1) as sock:
            sock.sendall(struct.pack('!I', 8 * 1024 * 1024 + 1))
        self.assertIn('nodes', self.client.request('GET_STATUS'))
        with self.assertRaises(RemoteError):
            self.client.request('UNKNOWN_OPERATION')

    def test_silent_worker_timeout_reassign_and_stale_attempt(self):
        version = self.prepare()
        # The node ACKs but never calls back, reproducing a process dying mid-task.
        self.workers[0]._process = lambda task: time.sleep(1.6)
        job = self.client.request('SUBMIT_JOB', dict(version=version, mode='distributed', options={}))['job_id']
        status = self.wait(job)
        self.assertEqual(status['status'], 'SUCCEEDED', status)
        tasks = self.coordinator.scheduler.task_status(job)
        retried = next(task for task in tasks if task['attempt'] > 1)
        self.assertLessEqual(retried['attempt'], 3)
        self.assertNotEqual(retried['node_id'], '1')
        ack = self.client.request('TASK_RESULT', dict(task_id=retried['task_id'], attempt=1,
                                 node_id='1', result={}))
        self.assertFalse(ack['accepted'])
        self.assertEqual(len(self.client.get_all_results(job)['rows']), 500)

    def test_update_primary_preserves_submitted_snapshot_and_reconnect_syncs(self):
        version = self.prepare()
        before = self.client.request('DATA_QUERY', dict(version=version, offset=0, limit=1))['rows'][0]
        operation = self.client.request('DATA_MUTATION', dict(operation='update_grade', entity='grades',
            data=dict(student_id=before['student_id'], kode_mk=before['kode_mk'], nilai=12.34)))['job_id']
        updated = self.wait(operation)
        self.assertEqual(updated['status'], 'SUCCEEDED', updated)
        new_version = updated['result']['version']
        old = self.client.request('DATA_QUERY', dict(version=version, offset=0, limit=1))['rows'][0]
        self.assertEqual(old, before)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            nodes = self.client.request('GET_STATUS')['nodes']
            if all(new_version in node['versions'] for node in nodes):
                break
            time.sleep(0.05)
        self.assertTrue(all(new_version in node['versions'] for node in nodes))
        self.assertEqual(self.client.request('DATA_QUERY', dict(version=new_version, offset=0, limit=1))['rows'][0]['nilai'], 12.34)

    def test_peer_request_is_sent_from_worker_to_worker(self):
        self.prepare()
        result = Client(*self.workers[0].address).request('CHECK_PEER',
            dict(host=self.workers[1].address[0], port=self.workers[1].address[1]))
        self.assertEqual(result['node_id'], '2')

    def test_queue_bound_and_rules_mismatch(self):
        import threading
        version = self.prepare()
        with self.assertRaises(RemoteError) as caught:
            Client(*self.workers[0].address).request('PROCESS_TASK', dict(
                task_id='not-dispatched', attempt=1, version=version, rules_hash='incorrect', student_ids=[1]))
        self.assertEqual(caught.exception.code, 'RULES_MISMATCH')
        gate = threading.Event()
        futures = []
        try:
            for _ in range(16):
                futures.append(self.coordinator.background.submit(gate.wait))
            with self.assertRaises(RemoteError) as caught:
                self.client.request('SUBMIT_JOB', dict(version=version, mode='sequential', options={}))
            self.assertEqual(caught.exception.code, 'BUSY')
            self.assertEqual(self.coordinator.writer.submit(lambda db: db.execute(
                'SELECT COUNT(*) FROM jobs').fetchone()[0]).result(), 0)
        finally:
            gate.set()
            for future in futures:
                future.result(timeout=5)

    def test_stale_callback_during_active_attempt_is_ignored(self):
        version = self.prepare()
        original = self.workers[0]._process
        acknowledgments = []
        def stale_then_valid(task):
            acknowledgments.append(self.client.request('TASK_RESULT', dict(
                task_id=task['task_id'], attempt=0, node_id='1', result={})))
            original(task)
        self.workers[0]._process = stale_then_valid
        job = self.client.request('SUBMIT_JOB', dict(version=version, mode='distributed', options={}))['job_id']
        self.assertEqual(self.wait(job)['status'], 'SUCCEEDED')
        self.assertEqual(len(acknowledgments), 1)
        self.assertFalse(acknowledgments[0]['accepted'])
        self.assertEqual(len(self.client.get_all_results(job)['rows']), 500)

    def test_version_mismatch_syncs_before_retry(self):
        version = self.prepare()
        # Simulate stale registry advertising a replica that is not actually present.
        replica = self.workers[0].replica(version)
        moved = replica.with_suffix('.saved')
        replica.rename(moved)
        job = self.client.request('SUBMIT_JOB', dict(version=version, mode='distributed', options={}))['job_id']
        self.assertEqual(self.wait(job)['status'], 'SUCCEEDED')
        deadline = time.monotonic() + 3
        while not replica.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertTrue(replica.exists())


class RestartTests(unittest.TestCase):
    def test_coordinator_restart_recovers_jobs_and_live_worker_reregisters(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = replace(Settings(), storage=Path(tmp), port=0,
                               heartbeat_interval=0.1, offline_timeout=0.5)
            first = Coordinator(settings)
            first.start()
            worker = Worker('1', '127.0.0.1', 0, first.address, Path(tmp) / 'node_1', settings)
            second = None
            worker.start()
            try:
                client = Client(*first.address)
                operation = client.request('GENERATE_DATA', {'record_count': 2500, 'seed': 42})['job_id']
                version = client.wait_job(operation)['result']['version']
                job = first.app.submit_job(version, 'distributed', {})
                first.writer.submit(lambda db: db.execute(
                    "UPDATE jobs SET status='RUNNING' WHERE job_id=?", (job,)).rowcount).result()
                address = first.address
                first.close()
                second = Coordinator(replace(settings, port=address[1]))
                second.start()
                client = Client(*second.address)
                self.assertEqual(client.request('GET_JOB', {'job_id': job})['status'], 'FAILED')
                self.assertEqual(client.get_all_results(job)['rows'], [])
                deadline = time.monotonic() + 4
                while not client.request('GET_STATUS')['nodes'] and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertEqual(client.request('GET_STATUS')['nodes'][0]['node_id'], '1')
            finally:
                worker.close()
                first.close()
                if second:
                    second.close()
