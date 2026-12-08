"""Application dispatch/persistence, independent of TCP and scheduling.

Transport submits once, queues execute_job in its background executor, then polls.
Engines return FinalResult; distributed engine owns retries/attempt deduplication.
"""
from dataclasses import asdict
from datetime import datetime, timezone
from uuid import uuid4
import json
from config.settings import load_rules
from core.models import JobStatus
from core.grade_processor import process_partition
from core.reducer import reduce_results

def utc_now():
    return datetime.now(timezone.utc).isoformat()

def sequential_engine(records, rules, options):
    return reduce_results([process_partition(records, rules)])

class CoordinatorApplication:
    def __init__(self, writer, load_records, rules=None):
        self.writer, self.load_records = writer, load_records
        self.rules = rules or load_rules()
        self.engines = {'sequential': sequential_engine}
        self.writer.submit(lambda db: db.execute(
            "UPDATE jobs SET status='FAILED', error='interrupted', finished_at=? "
            "WHERE status IN ('RUNNING','QUEUED')", (utc_now(),)).rowcount).result()

    def register_engine(self, mode, engine):
        if mode not in ('multiprocessing', 'distributed'):
            raise ValueError('Unsupported processing mode')
        self.engines[mode] = engine

    def register_version(self, version, snapshot_path, record_count, sha256='', seed=None):
        """Called by snapshot publisher only after immutable snapshot validation."""
        self.writer.submit(lambda db: db.execute(
            'INSERT INTO dataset_versions VALUES (?,?,?,?,?,?)',
            (version, seed, record_count, sha256, str(snapshot_path), utc_now())
        ).rowcount).result()

    def submit_job(self, version, mode, options):
        if mode not in self.engines:
            raise ValueError(f'Engine {mode!r} is not integrated')
        if not isinstance(options, dict):
            raise ValueError('options must be an object')
        allowed = {'workers'} if mode == 'multiprocessing' else set()
        if set(options) - allowed:
            raise ValueError('Unsupported engine options')
        if 'workers' in options and (type(options['workers']) is not int or not 1 <= options['workers'] <= 64):
            raise ValueError('workers must be an integer 1..64')
        job_id = str(uuid4())
        def create(db):
            db.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?,NULL,NULL)',
                       (job_id, version, mode, self.rules.rules_hash, 'QUEUED', utc_now()))
            db.execute('INSERT INTO job_options VALUES (?,?)',
                       (job_id, json.dumps(options, allow_nan=False)))
        self.writer.submit(create).result()
        return job_id

    def execute_job(self, job_id):
        def claim(db):
            row = db.execute('SELECT * FROM jobs WHERE job_id=?', (job_id,)).fetchone()
            if row is None:
                raise KeyError(job_id)
            changed = db.execute("UPDATE jobs SET status='RUNNING' WHERE job_id=? AND status='QUEUED'",
                                 (job_id,)).rowcount
            return dict(row) if changed else None
        job = self.writer.submit(claim).result()
        if job is None:
            return
        try:
            if job['rules_hash'] != self.rules.rules_hash:
                raise ValueError('RULES_MISMATCH')
            records = self.load_records(job['version'])
            result = self.engines[job['mode']](records, self.rules, self.get_options(job_id))
            if result.record_count != len(records):
                raise ValueError('Incomplete engine result')
            expected_students = {r.student_id for r in records}
            if {s.student_id for s in result.student_results} != expected_students:
                raise ValueError('Engine result student coverage mismatch')
            if sum(s.total_courses for s in result.student_results) != len(records):
                raise ValueError('Engine result course count mismatch')
            if sum(result.grade_histogram.values()) != len(records):
                raise ValueError('Engine result histogram mismatch')
            if len({s.student_id for s in result.student_results}) != len(result.student_results):
                raise ValueError('Duplicate student result')
            data = asdict(result)
            statistics = {key: value for key, value in data.items() if key != 'student_results'}
            encoded = json.dumps(statistics, allow_nan=False)
            rows = [(job_id, s['student_id'], json.dumps(s, allow_nan=False)) for s in data['student_results']]
            def publish(db):
                db.executemany('INSERT INTO processing_results VALUES (?,?,?)', rows)
                db.execute('INSERT INTO job_statistics VALUES (?,?)', (job_id, encoded))
                db.execute("UPDATE jobs SET status='SUCCEEDED', finished_at=? WHERE job_id=?",
                           (utc_now(), job_id))
            self.writer.submit(publish).result()
        except Exception as exc:
            self.writer.submit(lambda db: db.execute(
                "UPDATE jobs SET status='FAILED', finished_at=?, error=? WHERE job_id=?",
                (utc_now(), str(exc), job_id)).rowcount).result()

    def get_job(self, job_id):
        row = self.writer.submit(lambda db: db.execute(
            'SELECT * FROM jobs WHERE job_id=?', (job_id,)).fetchone()).result()
        if row is None:
            raise KeyError(job_id)
        return JobStatus(job_id, row['status'], float(row['status'] == 'SUCCEEDED'),
                         row['version'], row['error'], row['status'] == 'SUCCEEDED')

    def get_options(self, job_id):
        row = self.writer.submit(lambda db: db.execute(
            'SELECT options_json FROM job_options WHERE job_id=?', (job_id,)).fetchone()).result()
        return json.loads(row[0]) if row else {}

    def get_results(self, job_id, offset=0, limit=100):
        if type(offset) is not int or type(limit) is not int or offset < 0 or not 1 <= limit <= 1000:
            raise ValueError('Invalid pagination')
        self.get_job(job_id)
        def read(db):
            rows = db.execute('SELECT result_json FROM processing_results WHERE job_id=? '
                              "ORDER BY json_extract(result_json, '$.nim') LIMIT ? OFFSET ?",
                              (job_id, limit, offset)).fetchall()
            stats = db.execute('SELECT statistics_json FROM job_statistics WHERE job_id=?', (job_id,)).fetchone()
            return {'rows': [json.loads(r[0]) for r in rows],
                    'statistics': json.loads(stats[0]) if stats else None}
        return self.writer.submit(read).result()
