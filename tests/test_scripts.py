"""Seli CLI gates: real launcher lifecycle and TCP-fed local benchmark."""
import json
import os
import queue
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from config.settings import ROOT
from distributed.client import Client


def available_ports(count):
    sockets = []
    try:
        for _ in range(count):
            sock = socket.socket()
            sock.bind(('127.0.0.1', 0))
            sockets.append(sock)
        return [sock.getsockname()[1] for sock in sockets]
    finally:
        for sock in sockets:
            sock.close()


class ScriptTests(unittest.TestCase):
    def command(self, module, *arguments, **kwargs):
        return subprocess.run([sys.executable, '-m', module, *map(str, arguments)],
                              cwd=ROOT, text=True, capture_output=True, timeout=40, **kwargs)

    def test_invalid_arguments_do_not_start_processes(self):
        for module, arguments in [
            ('scripts.run_cluster', ['--port', '0']),
            ('scripts.run_cluster', ['--port', '5000', '--worker-ports', '5000', '5002', '5003']),
            ('scripts.run_benchmark', ['--repeats', '0']),
            ('scripts.run_benchmark', ['--workers', '0']),
        ]:
            with self.subTest(module=module, arguments=arguments):
                result = self.command(module, *arguments)
                self.assertEqual(result.returncode, 2, result.stderr)

    def test_occupied_port_is_not_adopted_or_stopped(self):
        with socket.socket() as occupied:
            occupied.bind(('127.0.0.1', 0))
            occupied.listen()
            ports = available_ports(3)
            result = self.command('scripts.run_cluster', '--port', occupied.getsockname()[1],
                                  '--worker-ports', *ports)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('port', result.stderr.lower())
            self.assertGreater(occupied.fileno(), -1)

    def test_launcher_benchmark_and_graceful_shutdown(self):
        ports = available_ports(4)
        with tempfile.TemporaryDirectory() as tmp:
            storage = Path(tmp) / 'storage'
            process = subprocess.Popen([sys.executable, '-u', '-m', 'scripts.run_cluster',
                '--port', str(ports[0]), '--worker-ports', *map(str, ports[1:]),
                '--storage', str(storage), '--generate', '--startup-timeout', '15'],
                cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            output, lines = queue.Queue(), []
            def read_output():
                for line in process.stdout:
                    output.put(line)
            reader = threading.Thread(target=read_output, daemon=True)
            reader.start()
            try:
                deadline = time.monotonic() + 25
                while time.monotonic() < deadline:
                    try:
                        line = output.get(timeout=0.1)
                    except queue.Empty:
                        if process.poll() is not None:
                            break
                        continue
                    lines.append(line)
                    if 'Cluster ready' in line:
                        break
                self.assertTrue(any('Cluster ready' in line for line in lines), ''.join(lines))
                client = Client(port=ports[0])
                state = client.request('GET_STATUS')
                self.assertEqual(len(state['nodes']), 3)
                version = state['versions'][-1]['version']
                self.assertTrue(all(version in node['versions'] for node in state['nodes']))
                destination = Path(tmp) / 'results' / 'raw.csv'
                result = self.command('scripts.run_benchmark', '--port', ports[0],
                    '--workers', 2, '--repeats', 1, '--output', destination)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                report = json.loads(destination.with_suffix('.json').read_text())
                self.assertEqual(report['environment']['dataset_version'], version)
                self.assertEqual(report['environment']['record_count'], 2500)
                self.assertEqual(report['environment']['execution_location'], 'client CLI')
                self.assertEqual(len(report['raw_runs']), 2)
                self.assertIn('multiprocessing_2', report['medians'])
                self.assertEqual(len(destination.read_text().splitlines()), 3)
                remote_output = Path(tmp) / 'results' / 'remote.csv'
                remote = self.command('scripts.run_benchmark', '--port', ports[0], '--remote',
                    '--include-distributed', '--workers', 2, '--repeats', 1, '--output', remote_output)
                self.assertEqual(remote.returncode, 0, remote.stdout + remote.stderr)
                remote_report = json.loads(remote_output.with_suffix('.json').read_text())
                self.assertEqual(remote_report['environment']['execution_location'], 'coordinator')
                self.assertEqual(len(remote_report['distributed_report']['raw_runs']), 2)
                self.assertTrue(remote_output.with_name('remote_distributed.csv').exists())
                # Refuse accidental replacement of an existing experiment.
                before = destination.read_bytes()
                repeated = self.command('scripts.run_benchmark', '--port', ports[0],
                    '--workers', 2, '--repeats', 1, '--output', destination)
                self.assertNotEqual(repeated.returncode, 0)
                self.assertEqual(destination.read_bytes(), before)
                missing = self.command('scripts.run_benchmark', '--port', ports[0], '--version', 999,
                    '--workers', 2, '--repeats', 1, '--output', Path(tmp) / 'missing.csv')
                self.assertNotEqual(missing.returncode, 0)
                self.assertFalse((Path(tmp) / 'missing.csv').exists())
            finally:
                if process.poll() is None:
                    process.send_signal(signal.SIGINT)
                    try:
                        process.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                reader.join(timeout=2)
                process.stdout.close()
            self.assertEqual(process.returncode, 0, ''.join(lines))
            # Child listeners must not be left behind after Ctrl+C.
            for port in ports:
                with socket.socket() as probe:
                    probe.settimeout(0.2)
                    self.assertNotEqual(probe.connect_ex(('127.0.0.1', port)), 0)

    def test_missing_dataset_fails_without_implicit_generation(self):
        from dataclasses import replace
        from config.settings import Settings
        from distributed.coordinator import Coordinator
        with tempfile.TemporaryDirectory() as tmp:
            coordinator = Coordinator(replace(Settings(), storage=Path(tmp), port=0))
            coordinator.start()
            try:
                output = Path(tmp) / 'output.csv'
                result = self.command('scripts.run_benchmark', '--port', coordinator.address[1],
                                      '--output', output, '--workers', 2, '--repeats', 1)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('dataset', result.stderr.lower())
                self.assertEqual(coordinator._versions(), [])
                self.assertFalse(output.exists())
            finally:
                coordinator.close()

    def test_setup_is_idempotent_and_preserves_existing_grades(self):
        from scripts.setup import initialize
        from data_management.data_service import DataService
        from core.writer import SingleWriter
        with tempfile.TemporaryDirectory() as tmp:
            storage = Path(tmp)
            first = initialize(storage)
            self.assertEqual(first['record_count'], 2500)
            self.assertEqual(initialize(storage)['version'], first['version'])
            with SingleWriter(storage / 'primary.db') as writer:
                data = DataService(writer, storage)
                record = data.load_primary_records()[0]
                data.update_grade(record.student_id, record.kode_mk, 12.34)
            updated = initialize(storage)
            self.assertGreater(updated['version'], first['version'])
            with SingleWriter(storage / 'primary.db') as writer:
                data = DataService(writer, storage)
                self.assertEqual(data.load_records(updated['version'])[0].nilai, 12.34)

    def test_main_setup_entrypoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.command('main', 'setup', env=dict(os.environ, DPSDPS_STORAGE=tmp))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((Path(tmp) / 'primary.db').is_file())
            self.assertIn('2500', result.stdout)
