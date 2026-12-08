
"""Executable modules tested as four OS processes, not in-process mocks."""

import ast
import os
import queue
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from pathlib import Path

from config.settings import ROOT
from distributed.client import Client


class ProcessClusterTests(unittest.TestCase):

    def test_coordinator_and_three_worker_entrypoints(self):
        processes = []

        def launch(module, *arguments):
            popen_options = {}

            # Create a separate process group on Windows
            # so CTRL_C_EVENT can request graceful shutdown.
            if os.name == 'nt':
                popen_options['creationflags'] = (
                    subprocess.CREATE_NEW_PROCESS_GROUP
                )

            process = subprocess.Popen(
                [
                    sys.executable,
                    '-u',
                    '-m',
                    module,
                    *map(str, arguments)
                ],
                cwd=ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                **popen_options
            )

            processes.append(process)
            output = queue.Queue()

            def read_output():
                for line in process.stdout:
                    output.put(line)

            thread = threading.Thread(
                target=read_output,
                daemon=True
            )
            thread.start()

            deadline = time.monotonic() + 10
            lines = []

            while time.monotonic() < deadline:
                try:
                    line = output.get(timeout=0.1)
                except queue.Empty:
                    if process.poll() is not None:
                        break
                    continue

                lines.append(line)

                if 'listening on ' in line:
                    return ast.literal_eval(
                        line.split('listening on ', 1)[1].strip()
                    )

            self.fail(
                f'Startup failed for {module}: {lines}'
            )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            try:
                # Start coordinator as an independent process.
                address = launch(
                    'distributed.coordinator',
                    '--port', 0,
                    '--storage', root
                )

                # Start three independent worker processes.
                for node_id in ('1', '2', '3'):
                    launch(
                        'distributed.worker',
                        '--node-id', node_id,
                        '--port', 0,
                        '--coordinator-port', address[1],
                        '--storage', root / f'node_{node_id}'
                    )

                client = Client(*address, timeout=3)

                # Verify worker registration.
                self.assertEqual(
                    len(client.request('GET_STATUS')['nodes']),
                    3
                )

                # Generate the main dataset.
                generated = client.wait_job(
                    client.request(
                        'GENERATE_DATA',
                        dict(record_count=2500, seed=42)
                    )['job_id']
                )

                self.assertEqual(
                    generated['status'],
                    'SUCCEEDED',
                    generated
                )

                version = generated['result']['version']

                outputs = []

                # Compare sequential and distributed results.
                for mode in ('sequential', 'distributed'):
                    job = client.request(
                        'SUBMIT_JOB',
                        dict(
                            version=version,
                            mode=mode,
                            options={}
                        )
                    )['job_id']

                    self.assertEqual(
                        client.wait_job(job)['status'],
                        'SUCCEEDED'
                    )

                    outputs.append(
                        client.get_all_results(job)
                    )

                self.assertEqual(
                    outputs[0]['rows'],
                    outputs[1]['rows']
                )

                self.assertEqual(
                    len(outputs[1]['rows']),
                    500
                )

                self.assertEqual(
                    outputs[1]['statistics']['record_count'],
                    2500
                )

                # Terminate worker 3 to test real network failure.
                processes[-1].terminate()
                processes[-1].wait(timeout=5)

                deadline = time.monotonic() + 9

                while time.monotonic() < deadline:
                    node = next(
                        node
                        for node in client.request(
                            'GET_STATUS'
                        )['nodes']
                        if node['node_id'] == '3'
                    )

                    if node['status'] == 'OFFLINE':
                        break

                    time.sleep(0.1)

                self.assertEqual(
                    node['status'],
                    'OFFLINE'
                )

                # Restart worker 3 with its retained replica.
                launch(
                    'distributed.worker',
                    '--node-id', '3',
                    '--port', 0,
                    '--coordinator-port', address[1],
                    '--storage', root / 'node_3'
                )

                node = next(
                    node
                    for node in client.request(
                        'GET_STATUS'
                    )['nodes']
                    if node['node_id'] == '3'
                )

                self.assertEqual(
                    node['status'],
                    'ONLINE'
                )

                self.assertIn(
                    version,
                    node['versions']
                )

            finally:
                # Stop workers first, then coordinator.
                # This allows workers to finish callbacks while
                # the coordinator is still available.
                for process in reversed(processes):

                    if process.poll() is None:
                        try:
                            if os.name == 'nt':
                                process.send_signal(
                                    signal.CTRL_C_EVENT
                                )
                            else:
                                process.send_signal(
                                    signal.SIGINT
                                )

                        except (OSError, ValueError):
                            if process.poll() is None:
                                process.terminate()

                        try:
                            process.wait(timeout=8)

                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait(timeout=5)

                    if process.stdout:
                        process.stdout.close()


if __name__ == '__main__':
    unittest.main()
