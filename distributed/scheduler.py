"""Student-level scheduling, persisted attempts and exactly-once result acceptance."""
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from uuid import uuid4
from core.grade_processor import partition_students
from core.models import PartitionResult, StudentResult, SumCount
from core.reducer import reduce_results
from distributed.client import Client, RemoteError

def decode_partition(raw):
    part = PartitionResult(
        [StudentResult(**s) for s in raw['student_results']], raw['processed_records'],
        raw['grade_histogram'], {k: SumCount(**v) for k, v in raw['course_stats'].items()},
        {k: SumCount(**v) for k, v in raw['program_stats'].items()})
    reduce_results([part])
    if set(part.grade_histogram) != set('ABCDE'):
        raise ValueError('Invalid grade histogram')
    for student in part.student_results:
        if not math.isfinite(student.gpa) or not 0 <= student.gpa <= 4:
            raise ValueError('Invalid GPA')
        if not math.isfinite(student.average_score) or not 0 <= student.average_score <= 100:
            raise ValueError('Invalid average')
    return part

class Scheduler:
    def __init__(self, registry, writer, receiver, settings):
        self.registry, self.writer, self.receiver, self.settings = registry, writer, receiver, settings
        self.lock = threading.RLock()
        self.tasks = {}
        self.sync_node = None

    def task_status(self, job_id):
        return self.writer.submit(lambda db: [dict(row) for row in db.execute(
            'SELECT * FROM tasks WHERE job_id=? ORDER BY partition_id', (job_id,))]).result()

    def _save(self, task):
        self.writer.submit(lambda db: db.execute(
            'UPDATE tasks SET node_id=?, attempt=?, status=?, error=? WHERE task_id=?',
            (task['node_id'], task['attempt'], task['status'], task.get('error'), task['task_id'])
        ).rowcount).result()

    def run(self, records, rules, options):
        nodes = self.registry.eligible(options['_version'])
        if not nodes:
            raise RuntimeError('NODE_OFFLINE: no online worker with required version')
        partitions = [p for p in partition_students(records, len(nodes)) if p]
        if not partitions:
            return reduce_results([])
        tasks = []
        for index, records_part in enumerate(partitions):
            task = dict(task_id=str(uuid4()), job_id=options['_job_id'], partition_id=index,
                        node_id=None, attempt=0, status='PENDING', error=None,
                        event=threading.Event(), result=None,
                        ids=sorted({r.student_id for r in records_part}),
                        count=len(records_part), version=options['_version'], rules_hash=rules.rules_hash)
            with self.lock:
                self.tasks[task['task_id']] = task
            self.writer.submit(lambda db, t=task: db.execute(
                'INSERT INTO tasks VALUES (?,?,?,?,?,?,?)',
                (t['task_id'], t['job_id'], t['partition_id'], None, 0, 'PENDING', None)
            ).rowcount).result()
            tasks.append(task)
        try:
            with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
                futures = [pool.submit(self._execute, task, nodes[index % len(nodes)])
                           for index, task in enumerate(tasks)]
                parts = [future.result() for future in futures]
            return reduce_results(parts)
        finally:
            with self.lock:
                for task in tasks:
                    self.tasks.pop(task['task_id'], None)

    def _execute(self, task, first):
        tried = set()
        for attempt in range(1, self.settings.max_retries + 2):
            eligible = self.registry.eligible(task['version'])
            candidates = [node for node in eligible if node['node_id'] not in tried]
            if not candidates:
                candidates = eligible
            if not candidates:
                break
            preferred = next((node for node in candidates if node['node_id'] == first['node_id']), None)
            node = preferred if attempt == 1 and preferred else candidates[0]
            tried.add(node['node_id'])
            with self.lock:
                task.update(node_id=node['node_id'], attempt=attempt, status='RUNNING', error=None, result=None)
                task['event'].clear()
                self._save(task)
            try:
                client = Client(node['host'], node['port'], self.settings.connection_timeout, 'coordinator')
                client.request('PROCESS_TASK', dict(job_id=task['job_id'], task_id=task['task_id'],
                    attempt=attempt, version=task['version'], rules_hash=task['rules_hash'], student_ids=task['ids']))
                deadline = time.monotonic() + self.settings.task_timeout
                while not task['event'].wait(0.05):
                    if time.monotonic() >= deadline:
                        raise TimeoutError('TIMEOUT: worker task expired')
                    if self.registry.get(node['node_id'])['status'] == 'OFFLINE':
                        raise ConnectionError('NODE_OFFLINE: heartbeat expired')
                with self.lock:
                    if task['status'] == 'SUCCEEDED':
                        return task['result']
                    raise RuntimeError(task.get('error') or 'Worker task failed')
            except Exception as exc:
                with self.lock:
                    if task['status'] == 'SUCCEEDED':
                        return task['result']
                    task.update(status='PENDING', error=str(exc)[:500])
                    self._save(task)
                if isinstance(exc, RemoteError) and exc.code == 'VERSION_MISMATCH' and self.sync_node:
                    try:
                        self.sync_node(node['node_id'], task['version'])
                    except (OSError, ValueError, KeyError):
                        pass
        with self.lock:
            task.update(status='FAILED', error=task.get('error') or 'NODE_OFFLINE: no eligible workers')
            self._save(task)
        raise RuntimeError(f"Task failed after bounded retries: {task['error']}")

    def accept(self, payload, failed=False):
        with self.lock:
            task = self.tasks.get(payload['task_id'])
            if (task is None or task['status'] != 'RUNNING' or
                    type(payload.get('attempt')) is not int or task['attempt'] != payload['attempt'] or
                    task['node_id'] != payload.get('node_id')):
                return {'accepted': False, 'duplicate_or_stale': True}
            try:
                if failed:
                    raise ValueError(payload['error'])
                raw = self.receiver.consume_result(payload['transfer_id'], task['task_id'], task['attempt'])
                part = decode_partition(raw)
                if ({s.student_id for s in part.student_results} != set(task['ids']) or
                        part.processed_records != task['count']):
                    raise ValueError('Result does not match assigned partition')
                task.update(status='SUCCEEDED', result=part, error=None)
            except Exception as exc:
                task.update(status='FAILED', error=str(exc)[:500])
            self._save(task)
            task['event'].set()
            return {'accepted': True}
