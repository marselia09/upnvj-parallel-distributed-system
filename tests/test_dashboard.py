"""Live Streamlit interactions against the actual coordinator and three workers."""
import os
import sys
import signal
import subprocess
import time
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from tests.test_scripts import available_ports

from config.settings import ROOT, Settings
from distributed.client import Client
from distributed.coordinator import Coordinator
from distributed.worker import Worker


class LiveDashboardTests(unittest.TestCase):
    def setUp(self):
        from streamlit.testing.v1 import AppTest
        # AppTest replaces sys.modules['__main__']; do not leak it to later spawn tests.
        main_module = sys.modules['__main__']
        self.addCleanup(lambda: sys.modules.__setitem__('__main__', main_module))
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        ports = available_ports(4)
        self.settings = replace(Settings(), storage=Path(temporary.name), port=ports[0],
                                heartbeat_interval=0.1, offline_timeout=1)
        processes = []
        def cleanup():
            for process in reversed(processes):
                if process.poll() is None:
                    process.send_signal(signal.SIGINT)
                    try:
                        process.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
        self.addCleanup(cleanup)
        def launch(module, *arguments):
            process = subprocess.Popen([sys.executable, '-m', module, *map(str, arguments)], cwd=ROOT,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            processes.append(process)
        launch('distributed.coordinator', '--port', ports[0], '--storage', self.settings.storage)
        self.client = Client(port=ports[0])
        def wait_ready(expected):
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if any(process.poll() is not None for process in processes):
                    self.fail('UI backend process exited during startup')
                try:
                    if len(self.client.request('GET_STATUS')['nodes']) >= expected:
                        return
                except (OSError, ValueError):
                    pass
                time.sleep(0.05)
            self.fail('UI backend startup timed out')
        wait_ready(0)
        for number, port in enumerate(ports[1:], 1):
            launch('distributed.worker', '--node-id', number, '--port', port,
                '--coordinator-port', ports[0], '--storage', self.settings.storage / f'node_{number}')
        wait_ready(3)
        operation = self.client.request('GENERATE_DATA', {'record_count': 2500, 'seed': 42})['job_id']
        self.version = self.client.wait_job(operation, interval=0.02)['result']['version']
        environment = patch.dict(os.environ, {'DPSDPS_HOST': '127.0.0.1',
                                             'DPSDPS_PORT': str(ports[0])})
        environment.start()
        self.addCleanup(environment.stop)
        self.app = AppTest.from_file(str(ROOT / 'dashboard/app.py'), default_timeout=25).run()

    def button(self, label):
        return next(button for button in self.app.button if button.label == label)

    def select(self, label):
        return next(item for item in self.app.selectbox if item.label == label)

    def page(self, value):
        self.app.radio[0].set_value(value).run()
        self.assertFalse(self.app.exception, [item.message for item in self.app.exception])

    def test_live_pages_and_processing_reruns(self):
        self.assertFalse(self.app.exception)
        self.assertEqual(next(item.value for item in self.app.metric if item.label == 'Total Mahasiswa'), '500')
        for page in ('Data Mahasiswa', 'Data Nilai', 'Statistik Akademik', 'Distributed System', 'Documentation'):
            self.page(page)
        self.page('Processing')
        self.select('Mode pemrosesan').set_value('multiprocessing').run()
        self.button('Jalankan pemrosesan').click().run()
        self.assertFalse(self.app.exception)
        job_id = self.app.session_state['last_submitted_job']
        self.assertEqual(self.client.wait_job(job_id, interval=0.02)['status'], 'SUCCEEDED')
        for _ in range(3):
            self.app.run()
            self.assertFalse(self.app.exception)
        count = sum(row['kind'] == 'processing' for row in self.client.request('GET_JOBS')['rows'])
        self.assertEqual(count, 1)
        self.assertEqual(len(self.client.get_all_results(job_id)['rows']), 500)

    def test_dashboard_runs_server_benchmark(self):
        self.page('Benchmark')
        self.app.multiselect[0].set_value([2]).run()
        repeat = next(item for item in self.app.number_input if item.label == 'Pengulangan')
        repeat.set_value(1).run()
        self.button('Jalankan benchmark').click().run()
        self.assertFalse(self.app.exception)
        job_id = self.app.session_state['last_submitted_job']
        job = self.client.wait_job(job_id, interval=0.03)
        self.assertEqual(job['status'], 'SUCCEEDED', job)
        self.app.run()
        self.assertFalse(self.app.exception)
        self.assertEqual(job['result']['environment']['execution_location'], 'coordinator')
        self.assertTrue(self.app.get('plotly_chart'))

    def test_offline_backend_shows_error_without_demo_fallback(self):
        import socket
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        widget = next(item for item in self.app.number_input if item.label == 'Coordinator port')
        widget.set_value(port).run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any('Backend tidak terhubung' in error.value for error in self.app.error))
        self.assertFalse(any(metric.label == 'Total Mahasiswa' for metric in self.app.metric))

    def test_grade_mutation_publishes_new_version_without_changing_old(self):
        before = self.client.request('DATA_QUERY', dict(version=self.version, offset=0, limit=1))['rows'][0]
        self.page('Data Nilai')
        widget = next(item for item in self.app.number_input if item.label == 'Nilai baru')
        widget.set_value(88.0)
        self.select('Kode mata kuliah').set_value(before['kode_mk'])
        self.button('Update nilai dan publish snapshot').click().run()
        self.assertFalse(self.app.exception)
        job_id = self.app.session_state['last_submitted_job']
        job = self.client.wait_job(job_id, interval=0.02)
        self.assertEqual(job['status'], 'SUCCEEDED', job)
        after_version = job['result']['version']
        self.assertGreater(after_version, self.version)
        current = self.client.request('DATA_QUERY', dict(version=after_version, offset=0, limit=1))['rows'][0]
        self.assertEqual(current['nilai'], 88.0)
        self.assertEqual(self.client.request('DATA_QUERY', dict(version=self.version, offset=0, limit=1))['rows'][0], before)
