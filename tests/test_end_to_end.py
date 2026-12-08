"""All engines, server benchmark, persisted options and UI share one backend."""
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from config.settings import Settings
from distributed.client import Client, RemoteError
from distributed.coordinator import Coordinator
from distributed.worker import Worker


class EndToEndTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        settings = replace(Settings(), storage=self.root, port=0, heartbeat_interval=0.1,
                           offline_timeout=1, connection_timeout=2, task_timeout=2)
        self.coordinator = Coordinator(settings)
        self.coordinator.start()
        self.addCleanup(self.coordinator.close)
        self.client = Client(*self.coordinator.address, timeout=3)
        self.workers = []
        for number in range(1, 4):
            worker = Worker(str(number), '127.0.0.1', 0, self.coordinator.address,
                            self.root / f'node_{number}', settings)
            worker.start()
            self.workers.append(worker)
            self.addCleanup(worker.close)
        operation = self.client.request('GENERATE_DATA', {'record_count': 2500, 'seed': 42})['job_id']
        generated = self.client.wait_job(operation, interval=0.02)
        self.assertEqual(generated['status'], 'SUCCEEDED', generated)
        self.version = generated['result']['version']

    def test_all_three_modes_equal_and_options_persist(self):
        results = []
        for mode in ('sequential', 'multiprocessing', 'distributed'):
            options = {'workers': 2} if mode == 'multiprocessing' else {}
            job_id = self.client.request('SUBMIT_JOB', dict(version=self.version, mode=mode, options=options))['job_id']
            job = self.client.wait_job(job_id, interval=0.02)
            self.assertEqual(job['status'], 'SUCCEEDED', job)
            results.append(self.client.get_all_results(job_id))
            self.assertEqual(job['options'], options)
            # Exercise the stricter paginated client API merged from origin/main.
            page = self.client.get_results(job_id, offset=7, limit=17)
            self.assertEqual(page['rows'], results[-1]['rows'][7:24])
            self.assertEqual(self.client.get_all_results(job_id, limit=73)['rows'], results[-1]['rows'])
        self.assertEqual(len(results[0]['rows']), 500)
        for result in results[1:]:
            self.assertEqual(result['rows'], results[0]['rows'])
            self.assertEqual(result['statistics']['record_count'], 2500)
        status = self.client.request('GET_STATUS')
        self.assertEqual(status['rules_hash'], self.coordinator.app.rules.rules_hash)
        self.assertEqual([band[1] for band in status['rules']['bands']], list('ABCDE'))
        history = self.client.request('GET_JOBS', {'offset': 0, 'limit': 100})
        self.assertGreaterEqual(history['total'], 4)

    def test_invalid_engine_options_are_rejected_without_job(self):
        for options in ({'workers': True}, {'workers': 0}, {'workers': 1.5}, {'unexpected': 2}, []):
            with self.subTest(options=options), self.assertRaises(RemoteError):
                self.client.request('SUBMIT_JOB', dict(version=self.version, mode='multiprocessing', options=options))
        self.assertEqual(self.coordinator.writer.submit(lambda db: db.execute(
            'SELECT COUNT(*) FROM jobs').fetchone()[0]).result(), 0)

    def test_remote_benchmark_and_distributed_measurements(self):
        operation = self.client.request('RUN_BENCHMARK', dict(version=self.version,
            workers=[2], repeats=1, include_distributed=True))['job_id']
        result = self.client.wait_job(operation, interval=0.03)
        self.assertEqual(result['status'], 'SUCCEEDED', result)
        report = result['result']
        self.assertEqual(report['environment']['execution_location'], 'coordinator')
        self.assertEqual(report['environment']['dataset_version'], self.version)
        self.assertEqual(len(report['raw_runs']), 2)
        distributed = report['distributed_report']
        self.assertEqual({run['mode'] for run in distributed['raw_runs']}, {'sequential', 'distributed'})
        self.assertEqual(len(distributed['raw_runs']), 2)
        self.assertGreater(report['medians']['sequential']['elapsed_s'], 0)
        self.assertTrue(Path(report['artifacts']['raw_csv']).is_file())
        self.assertTrue(Path(report['artifacts']['report_json']).is_file())
        self.assertEqual(self.coordinator.writer.submit(lambda db: db.execute(
            'SELECT COUNT(*) FROM benchmark_results').fetchone()[0]).result(), 4)

    def test_benchmark_input_limits(self):
        for change in ({'workers': []}, {'workers': [2, 2]}, {'workers': [True]},
                       {'workers': [1000]}, {'repeats': 0}, {'repeats': True},
                       {'include_distributed': 'yes'}, {'version': 999}):
            request = dict(version=self.version, workers=[2], repeats=1)
            request.update(change)
            with self.subTest(change=change), self.assertRaises(RemoteError):
                self.client.request('RUN_BENCHMARK', request)

    def test_active_distributed_job_remains_pinned_while_primary_changes(self):
        import threading
        entered, release = threading.Event(), threading.Event()
        original = self.coordinator.app.engines['distributed']
        def delayed(records, rules, options):
            entered.set()
            if not release.wait(8):
                raise TimeoutError('Test did not release processing')
            return original(records, rules, options)
        self.coordinator.app.register_engine('distributed', delayed)
        old = self.client.request('DATA_QUERY', dict(version=self.version, offset=0, limit=1))['rows'][0]
        job = self.client.request('SUBMIT_JOB', dict(version=self.version, mode='distributed', options={}))['job_id']
        try:
            self.assertTrue(entered.wait(5))
            mutation = self.client.request('DATA_MUTATION', dict(version=self.version,
                operation='update_grade', entity='grades', data=dict(student_id=old['student_id'],
                kode_mk=old['kode_mk'], nilai=12.34)))['job_id']
            updated = self.client.wait_job(mutation, interval=0.02)
            self.assertEqual(updated['status'], 'SUCCEEDED', updated)
            self.assertGreater(updated['result']['version'], self.version)
        finally:
            release.set()
        self.assertEqual(self.client.wait_job(job, interval=0.02)['status'], 'SUCCEEDED')
        baseline = self.client.request('SUBMIT_JOB', dict(version=self.version, mode='sequential', options={}))['job_id']
        self.assertEqual(self.client.wait_job(baseline, interval=0.02)['status'], 'SUCCEEDED')
        self.assertEqual(self.client.get_all_results(job)['rows'], self.client.get_all_results(baseline)['rows'])
