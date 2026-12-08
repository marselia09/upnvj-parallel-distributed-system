"""Server-side benchmark orchestration and persisted experimental artifacts."""
import json
import time
from dataclasses import asdict
from datetime import datetime, timezone
from uuid import uuid4
from parallel.benchmark import save_raw_csv
from parallel.metrics import get_environment

class BenchmarkService:
    def __init__(self, parallel, app, execute_job, writer, storage):
        self.parallel, self.app, self.execute_job = parallel, app, execute_job
        self.writer, self.storage = writer, storage

    def run(self, manifest, workers, repeats, include_distributed=False):
        version = manifest['version']
        report = self.parallel.run_benchmark(version, workers, repeats)
        experiment_id = str(uuid4())
        report.environment.update(experiment_id=experiment_id, execution_location='coordinator',
            dataset_version=version, seed=manifest['seed'], snapshot_sha256=manifest['sha256'],
            record_count=manifest['record_count'], rules_hash=self.app.rules.rules_hash,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            run_order='sequential then each pool size, alternating per repeat',
            per_run_io='read_s/write_s=0: in-memory engine timings; snapshot/export I/O measured separately')
        distributed = self._distributed(version, repeats, manifest) if include_distributed else None
        destination = self.storage / 'benchmarks' / experiment_id
        destination.mkdir(parents=True, exist_ok=False)
        start = time.perf_counter()
        raw_csv = save_raw_csv(report, destination / 'raw.csv')
        report.environment['raw_csv_export_s'] = time.perf_counter() - start
        output = asdict(report)
        output['distributed_report'] = distributed
        output['artifacts'] = dict(raw_csv=str(raw_csv), report_json=str(destination / 'report.json'))
        if distributed:
            import csv
            distributed_path = destination / 'distributed.csv'
            with distributed_path.open('w', newline='', encoding='utf-8') as stream:
                writer = csv.DictWriter(stream, fieldnames=list(distributed['raw_runs'][0]))
                writer.writeheader()
                writer.writerows(distributed['raw_runs'])
            output['artifacts']['distributed_csv'] = str(distributed_path)
        rows = report.raw_runs + (distributed['raw_runs'] if distributed else [])
        self.writer.submit(lambda db: db.executemany(
            'INSERT INTO benchmark_results VALUES (?,?,?,?,?,?,?,?)',
            [(str(uuid4()), row.get('job_id'), row['workers'], row['repeat_no'], row['elapsed_s'],
              row['record_count'], row.get('read_s', 0), row.get('write_s', 0)) for row in rows]
        ).rowcount).result()
        (destination / 'report.json').write_text(json.dumps(output, indent=2, allow_nan=False), encoding='utf-8')
        return output

    def _distributed(self, version, repeats, manifest):
        import statistics
        raw, reference = [], None
        for repeat in range(1, repeats + 1):
            for mode in ('sequential', 'distributed'):
                start = time.perf_counter()
                job_id = self.app.submit_job(version, mode, {})
                # Inline execution in the existing background job avoids nested queue deadlocks.
                self.execute_job(job_id)
                elapsed = time.perf_counter() - start
                status = self.app.get_job(job_id)
                if status.status != 'SUCCEEDED':
                    raise RuntimeError(f'{mode} benchmark failed: {status.error}')
                pages, offset = [], 0
                while True:
                    page = self.app.get_results(job_id, offset, 1000)['rows']
                    pages.extend(page)
                    if len(page) < 1000:
                        break
                    offset += len(page)
                if reference is None:
                    reference = pages
                elif pages != reference:
                    raise ValueError('Distributed benchmark results differ from sequential')
                tasks = self.writer.submit(lambda db: db.execute(
                    'SELECT COUNT(DISTINCT node_id) FROM tasks WHERE job_id=?', (job_id,)).fetchone()[0]).result()
                raw.append(dict(mode=mode, workers=tasks if mode == 'distributed' else 1,
                    repeat_no=repeat, record_count=manifest['record_count'], elapsed_s=elapsed,
                    read_s=0.0, write_s=0.0, job_id=job_id))
        medians = {mode: statistics.median(row['elapsed_s'] for row in raw if row['mode'] == mode)
                   for mode in ('sequential', 'distributed')}
        return dict(raw_runs=raw, medians=medians,
            speedup=medians['sequential'] / medians['distributed'],
            throughput={mode: manifest['record_count'] / elapsed for mode, elapsed in medians.items()},
            environment=dict(get_environment(), dataset_version=version,
                timing_boundary='coordinator submit through final persistence, including snapshot read and task TCP transfer; client polling excluded'))
