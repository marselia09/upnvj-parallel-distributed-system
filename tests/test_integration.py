import tempfile
import unittest
from pathlib import Path

from core.models import GradeRecord
from core.grade_processor import process_partition, partition_students
from core.reducer import reduce_results
from config.settings import load_rules
from core.writer import SingleWriter
from core.application import CoordinatorApplication


def fixture():
    return [GradeRecord(1, 1, 'Ana', '001', 'TI', 'A', 'Algoritma', 3, 90),
            GradeRecord(2, 1, 'Ana', '001', 'TI', 'B', 'Basis Data', 2, 70),
            GradeRecord(3, 2, 'Budi', '002', 'TI', 'A', 'Algoritma', 3, 85)]


class IntegrationTests(unittest.TestCase):
    def test_fixture_and_partition_equivalence(self):
        rules = load_rules()
        baseline = reduce_results([process_partition(fixture(), rules)])
        result = baseline.student_results[0]
        self.assertAlmostEqual(result.gpa, 3.2)
        self.assertEqual(result.average_score, 80)
        self.assertEqual(result.passed_courses, 2)
        actual = reduce_results([process_partition(p, rules)
                                 for p in partition_students(fixture(), 3)])
        self.assertEqual(actual, baseline)
        self.assertEqual(actual.ranking, [2, 1])
        self.assertEqual(actual.program_stats['TI'].count, 3)

    def test_reject_duplicate_students_between_partitions(self):
        part = process_partition(fixture(), load_rules())
        with self.assertRaises(ValueError):
            reduce_results([part, part])

    def test_invalid_grades(self):
        from dataclasses import replace
        for value in [-1, 101, float('nan'), True]:
            with self.assertRaises(ValueError):
                process_partition([replace(fixture()[0], nilai=value)], load_rules())

    def test_writer_rollback_and_job_atomicity(self):
        with tempfile.TemporaryDirectory() as tmp:
            with SingleWriter(Path(tmp) / 'primary.db') as writer:
                app = CoordinatorApplication(writer, lambda version: fixture())
                app.register_version(1, 'fixture', 3)
                job = app.submit_job(1, 'sequential', {})
                self.assertEqual(app.get_job(job).status, 'QUEUED')
                app.execute_job(job)
                self.assertEqual(app.get_job(job).status, 'SUCCEEDED')
                self.assertEqual(len(app.get_results(job)['rows']), 2)
                with self.assertRaises(RuntimeError):
                    writer.submit(lambda db: self.fail_transaction(db)).result()
                self.assertEqual(app.get_job(job).status, 'SUCCEEDED')

    @staticmethod
    def fail_transaction(db):
        db.execute("UPDATE jobs SET status='FAILED'")
        raise RuntimeError('rollback')

    def test_failed_engine_and_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            with SingleWriter(Path(tmp) / 'primary.db') as writer:
                app = CoordinatorApplication(writer, lambda version: fixture())
                app.register_version(1, 'fixture', 3)
                def broken(records, rules, options):
                    raise RuntimeError('engine failed')
                app.register_engine('distributed', broken)
                job = app.submit_job(1, 'distributed', {})
                app.execute_job(job)
                self.assertEqual(app.get_job(job).status, 'FAILED')
                self.assertEqual(app.get_results(job)['rows'], [])
                writer.submit(lambda db: db.execute(
                    "UPDATE jobs SET status='RUNNING' WHERE job_id=?", (job,))).result()
                CoordinatorApplication(writer, lambda version: fixture())
                self.assertEqual(app.get_job(job).status, 'FAILED')

    def test_engine_cannot_publish_missing_students(self):
        from dataclasses import replace
        with tempfile.TemporaryDirectory() as tmp:
            with SingleWriter(Path(tmp) / 'primary.db') as writer:
                app = CoordinatorApplication(writer, lambda version: fixture())
                app.register_version(1, 'fixture', 3)
                result = reduce_results([process_partition(fixture(), load_rules())])
                app.register_engine('distributed', lambda *args: replace(result, student_results=[]))
                job = app.submit_job(1, 'distributed', {})
                app.execute_job(job)
                self.assertEqual(app.get_job(job).status, 'FAILED')
                self.assertEqual(app.get_results(job)['rows'], [])


if __name__ == '__main__':
    unittest.main()
