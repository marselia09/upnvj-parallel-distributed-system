"""Benchmark a TCP snapshot locally or submit a background coordinator benchmark."""
import argparse
import json
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from config.settings import ROOT, Settings, load_rules
from core.models import GradeRecord
from core.validators import validate_records
from distributed.client import Client
from parallel.benchmark import run_benchmark_records, save_raw_csv
from scripts.run_cluster import port_number, positive_timeout


def worker_count(value):
    number = int(value)
    if not 1 <= number <= 64:
        raise argparse.ArgumentTypeError('workers must be 1..64')
    return number


def repeat_count(value):
    number = int(value)
    if not 1 <= number <= 100:
        raise argparse.ArgumentTypeError('repeats must be 1..100')
    return number


def fetch_snapshot(client, version=None):
    manifests = client.request('GET_STATUS')['versions']
    if not manifests:
        raise ValueError('No dataset available. Generate a dataset on the coordinator first.')
    if version is None:
        version = manifests[-1]['version']
    manifest = next((row for row in manifests if row['version'] == version), None)
    if manifest is None:
        raise ValueError(f'Dataset version {version} does not exist')
    records, offset = [], 0
    while True:
        page = client.request('DATA_QUERY', dict(version=version, offset=offset, limit=1000))
        if page['total'] != manifest['record_count']:
            raise ValueError('Snapshot page total differs from manifest')
        records.extend(GradeRecord(**row) for row in page['rows'])
        offset += len(page['rows'])
        if offset >= page['total']:
            break
        if not page['rows']:
            raise ValueError('Incomplete snapshot pagination')
    if len(records) != manifest['record_count']:
        raise ValueError('Snapshot record count mismatch')
    validation = validate_records(records)
    if not validation.valid:
        raise ValueError(f'Snapshot validation failed: {validation.errors[0]}')
    return records, manifest


def run(args):
    output = args.output.resolve()
    metadata_path = output.with_suffix('.json')
    if output.exists() or metadata_path.exists():
        raise ValueError(f'Output already exists: {output} or {metadata_path}; choose a new --output')
    client = Client(args.host, args.port, timeout=args.timeout)
    if args.remote:
        manifests = client.request('GET_STATUS')['versions']
        if not manifests:
            raise ValueError('No dataset available. Generate a dataset on the coordinator first.')
        version = args.version or manifests[-1]['version']
        distributed_path = output.with_name(output.stem + '_distributed.csv')
        if args.include_distributed and distributed_path.exists():
            raise ValueError(f'Output already exists: {distributed_path}')
        job_id = client.request('RUN_BENCHMARK', dict(version=version, workers=args.workers,
            repeats=args.repeats, include_distributed=args.include_distributed))['job_id']
        job = client.wait_job(job_id, timeout=args.job_timeout)
        if job['status'] != 'SUCCEEDED':
            raise RuntimeError(job['error'])
        report = job['result']
        save_raw_csv(SimpleNamespace(raw_runs=report['raw_runs']), output)
        if report.get('distributed_report'):
            save_raw_csv(SimpleNamespace(raw_runs=report['distributed_report']['raw_runs']), distributed_path)
        metadata_path.write_text(json.dumps(report, indent=2, allow_nan=False), encoding='utf-8')
        print(json.dumps(dict(job_id=job_id, raw_csv=str(output), report_json=str(metadata_path),
            dataset_version=version, execution_location='coordinator',
            medians=report['medians'], speedup=report['speedup'], throughput=report['throughput']), indent=2))
        return
    start = time.perf_counter()
    records, manifest = fetch_snapshot(client, args.version)
    fetch_s = time.perf_counter() - start
    rules = load_rules()
    report = run_benchmark_records(records, rules, args.workers, args.repeats)
    report.environment.update(
        execution_location='client CLI', coordinator=f'{args.host}:{args.port}',
        dataset_version=manifest['version'], seed=manifest['seed'],
        snapshot_sha256=manifest['sha256'], record_count=len(records), rules_hash=rules.rules_hash,
        timestamp_utc=datetime.now(timezone.utc).isoformat(),
        timing_boundary='elapsed_s includes partition, process startup, compute and merge; '
                        'single TCP fetch/export are outside each repeated engine timing',
        snapshot_fetch_s=fetch_s,
        per_run_io='read_s/write_s=0: records already in memory; raw CSV export timed separately',
    )
    start = time.perf_counter()
    save_raw_csv(report, output)
    report.environment['raw_csv_export_s'] = time.perf_counter() - start
    metadata_path.write_text(json.dumps(asdict(report), indent=2, allow_nan=False), encoding='utf-8')
    print(json.dumps(dict(raw_csv=str(output), report_json=str(metadata_path),
        dataset_version=manifest['version'], execution_location='client CLI',
        medians=report.medians, speedup=report.speedup, throughput=report.throughput,
        efficiency=report.efficiency), indent=2, allow_nan=False))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default=Settings().host)
    parser.add_argument('--port', type=port_number, default=Settings().port)
    parser.add_argument('--version', type=int, help='Snapshot version; default is latest at start of fetch')
    parser.add_argument('--workers', type=worker_count, nargs='+', default=[2, 4, 8])
    parser.add_argument('--repeats', type=repeat_count, default=5)
    parser.add_argument('--timeout', type=positive_timeout, default=Settings().connection_timeout)
    parser.add_argument('--remote', action='store_true', help='Run benchmark on coordinator instead of local CLI')
    parser.add_argument('--include-distributed', action='store_true', help='Also measure sequential vs distributed; requires --remote')
    parser.add_argument('--job-timeout', type=positive_timeout, default=600)
    timestamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    parser.add_argument('--output', type=Path, default=ROOT / 'benchmark_results' / f'benchmark_{timestamp}.csv')
    args = parser.parse_args(argv)
    if args.version is not None and args.version < 1:
        parser.error('version must be positive')
    if len(set(args.workers)) != len(args.workers):
        parser.error('worker counts must be unique')
    if args.output.suffix.lower() != '.csv':
        parser.error('output must have a .csv extension')
    if args.include_distributed and not args.remote:
        parser.error('include-distributed requires --remote')
    if args.remote and args.repeats > 20:
        parser.error('coordinator supports at most 20 repeats')
    try:
        run(args)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f'Benchmark failed: {exc}\n')

if __name__ == '__main__':
    main()
