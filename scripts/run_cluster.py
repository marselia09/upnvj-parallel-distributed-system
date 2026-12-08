"""Launch only owned coordinator/worker processes; preserve datasets by default."""
import argparse
import json
import math
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

from config.settings import ROOT, Settings
from distributed.client import Client


def port_number(value):
    number = int(value)
    if not 1 <= number <= 65535:
        raise argparse.ArgumentTypeError('port must be 1..65535')
    return number


def positive_timeout(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError('timeout must be finite and positive')
    return number


def check_ports(host, ports):
    """Fail before launching if any listener already occupies a requested port."""
    sockets = []
    try:
        for port in ports:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sockets.append(sock)
            try:
                sock.bind((host, port))
            except OSError as exc:
                raise RuntimeError(f'Cannot bind {host} port {port}: {exc}') from exc
    finally:
        for sock in sockets:
            sock.close()


def stop_processes(processes):
    # Workers finish callbacks while the coordinator is still alive.
    for process in reversed(processes):
        if process.poll() is not None:
            continue
        try:
            process.send_signal(signal.SIGINT)
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        except ProcessLookupError:
            process.wait()


def run(args, nodes):
    check_ports(args.host, [args.port] + [node['port'] for node in nodes])
    processes = []
    address = '127.0.0.1' if args.host == '0.0.0.0' else args.host
    client = Client(address, args.port, timeout=min(2, args.startup_timeout))

    def launch(module, *arguments):
        process = subprocess.Popen([sys.executable, '-u', '-m', module, *map(str, arguments)], cwd=ROOT)
        processes.append(process)

    def check_alive():
        for process in processes:
            if process.poll() is not None:
                raise RuntimeError(f'Cluster child PID {process.pid} exited ({process.returncode})')

    def wait_ready(predicate, description):
        deadline = time.monotonic() + args.startup_timeout
        while time.monotonic() < deadline:
            check_alive()
            try:
                status = client.request('GET_STATUS')
                if predicate(status):
                    return status
            except (OSError, ValueError):
                pass
            time.sleep(0.1)
        raise TimeoutError(f'Timeout waiting for {description}')

    storage = args.storage.resolve()
    try:
        launch('distributed.coordinator', '--host', args.host, '--port', args.port, '--storage', storage)
        wait_ready(lambda _: True, 'coordinator')
        for node in nodes:
            launch('distributed.worker', '--node-id', node['node_id'], '--host', args.host,
                   '--port', node['port'], '--coordinator-host', address,
                   '--coordinator-port', args.port,
                   '--storage', storage / 'replicas' / f"node_{node['node_id']}")
        ids = {node['node_id'] for node in nodes}
        status = wait_ready(lambda state: ids <= {node['node_id'] for node in state['nodes']
                                                 if node['status'] == 'ONLINE'}, 'three workers')
        if args.generate:
            operation = client.request('GENERATE_DATA', dict(record_count=2500, seed=args.seed))['job_id']
            result = client.wait_job(operation, timeout=args.startup_timeout)
            check_alive()
            if result['status'] != 'SUCCEEDED':
                raise RuntimeError(f"Dataset generation failed: {result['error']}")
            status = client.request('GET_STATUS')
        if status['versions']:
            version = status['versions'][-1]['version']
            operation = client.request('SYNC_REQUEST', dict(version=version, node_ids=sorted(ids)))['job_id']
            result = client.wait_job(operation, timeout=args.startup_timeout)
            if result['status'] != 'SUCCEEDED':
                raise RuntimeError(f"Snapshot sync failed: {result['error']}")
            print(f'Cluster ready: {address}:{args.port}; 3 workers synced to snapshot v{version}', flush=True)
        else:
            print(f'Cluster ready: {address}:{args.port}; 3 workers; no dataset yet. '
                  'Use GENERATE_DATA, or start with --generate for the main dataset.', flush=True)
        if args.dashboard:
            environment = dict(os.environ, DPSDPS_HOST=address, DPSDPS_PORT=str(args.port))
            dashboard = subprocess.Popen([sys.executable, '-m', 'streamlit', 'run', 'dashboard/app.py',
                '--server.address', address, '--server.port', str(args.dashboard_port),
                '--server.headless', 'true', '--browser.gatherUsageStats', 'false'], cwd=ROOT, env=environment)
            processes.append(dashboard)
            print(f'Dashboard: http://{address}:{args.dashboard_port}', flush=True)
        print('Ctrl+C stops only the coordinator/workers started by this launcher.', flush=True)
        while True:
            check_alive()
            time.sleep(0.25)
    except KeyboardInterrupt:
        pass
    finally:
        stop_processes(processes)


def main(argv=None):
    # Background shells/nohup may inherit SIGINT=IGNORE; restore clean shutdown.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default=Settings().host)
    parser.add_argument('--port', type=port_number, default=Settings().port)
    parser.add_argument('--worker-ports', type=port_number, nargs=3)
    parser.add_argument('--storage', type=Path, default=Settings().storage)
    parser.add_argument('--generate', action='store_true',
                        help='Explicitly replace primary academic data with the 500x5 main dataset and publish a snapshot')
    parser.add_argument('--seed', type=int, default=Settings().seed)
    parser.add_argument('--startup-timeout', type=positive_timeout, default=30)
    parser.add_argument('--dashboard', action='store_true', help='Launch connected Streamlit UI with the cluster')
    parser.add_argument('--dashboard-port', type=port_number, default=8501)
    args = parser.parse_args(argv)
    try:
        configured = json.loads((ROOT / 'config/nodes.json').read_text())
        if len(configured) != 3:
            raise ValueError('config/nodes.json must define exactly 3 nodes')
        nodes = [dict(node_id=str(node['node_id']), port=node['port']) for node in configured]
        if args.worker_ports:
            for node, port in zip(nodes, args.worker_ports):
                node['port'] = port
        ids = [node['node_id'] for node in nodes]
        ports = [args.port] + [node['port'] for node in nodes]
        if len(set(ids)) != 3 or not all(node_id.isalnum() for node_id in ids):
            raise ValueError('Worker IDs must be unique and alphanumeric')
        if any(type(port) is not int or not 1 <= port <= 65535 for port in ports) or len(set(ports)) != 4:
            raise ValueError('Coordinator and worker ports must be distinct integers 1..65535')
        if args.dashboard:
            if args.dashboard_port in ports:
                raise ValueError('Dashboard port must be distinct from cluster ports')
            check_ports(args.host, [args.dashboard_port])
    except (OSError, KeyError, TypeError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    try:
        run(args, nodes)
    except (OSError, ValueError, RuntimeError, TimeoutError) as exc:
        parser.exit(1, f'Cluster failed: {exc}\n')

if __name__ == '__main__':
    main()
