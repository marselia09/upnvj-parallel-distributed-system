"""Gina executable acceptance gates; missing implementation must fail."""
import hashlib
import sqlite3
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from core.models import GradeRecord
from core.validators import validate_records
from core.writer import SingleWriter
from data_management import generator
from data_management.data_service import (
    DatasetIncompleteError,
    DataService,
    DataValidationError,
)
from tests.fixtures import academic_fixture


class DataAcceptanceTests(unittest.TestCase):
    def generate(self, count, seed):
        function = getattr(generator, 'generate_dataset', None)
        self.assertTrue(callable(function), 'TODO Gina: implement generate_dataset(record_count, seed)')
        return function(count, seed)

    def test_tc01_seed_and_exact_count(self):
        first = self.generate(2500, 42)
        self.assertEqual(len(first), 2500)
        self.assertEqual(first, self.generate(2500, 42))
        self.assertTrue(validate_records(first).valid)

    def test_main_dataset_has_500_students_and_five_courses_each(self):
        from collections import defaultdict
        records = self.generate(2500, 42)
        self.assertEqual(len(records), 2500)
        self.assertTrue(validate_records(records).valid)
        students = defaultdict(list)
        for record in records:
            students[record.student_id].append(record)
        self.assertEqual(len(students), 500)
        self.assertEqual(len({r.nim for r in records}), 500)
        courses = {r.kode_mk for r in records}
        self.assertEqual(len(courses), 5)
        for student_id, rows in students.items():
            with self.subTest(student_id=student_id):
                self.assertEqual(len(rows), 5)
                self.assertEqual({r.kode_mk for r in rows}, courses)

    def test_empty_dataset(self):
        self.assertEqual(self.generate(0, 42), [])

    def test_invalid_record_count(self):
        for count in (-1, True, 1.5):
            with self.subTest(count=count), self.assertRaises(ValueError):
                self.generate(count, 42)


class DataServiceTests(unittest.TestCase):
    """TC02, TC03, TC19 dan snapshot/manifest (data service + single writer)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.writer = SingleWriter(self.root / 'primary.db')
        self.addCleanup(self.writer.close)  # LIFO: writer ditutup sebelum folder dihapus
        self.service = DataService(self.writer, storage=self.root)

    def sql(self, statement, params=()):
        return self.writer.submit(lambda db: db.execute(statement, params).fetchall()).result()

    def count(self, table):
        return self.sql(f'SELECT COUNT(*) FROM {table}')[0][0]

    def main_dataset(self):
        records = generator.generate_dataset(2500, 42)
        self.service.replace_all(records)
        return records

    # ---- TC02: data tidak valid ditolak, tanpa partial commit ----
    def test_tc02_invalid_batch_rejected_without_partial_commit(self):
        good = academic_fixture()
        bad_cases = {
            'nilai -1': replace(good[0], nilai=-1),
            'nilai 101': replace(good[0], nilai=101),
            'nilai NaN': replace(good[0], nilai=float('nan')),
            'sks 0': replace(good[0], sks=0),
            'nama kosong': replace(good[0], nama=''),
        }
        for name, bad in bad_cases.items():
            with self.subTest(case=name), self.assertRaises(DataValidationError):
                self.service.insert_records([good[1], bad])  # satu valid + satu invalid
            self.assertEqual(self.count('grades'), 0)
            self.assertEqual(self.count('students'), 0)

    def test_tc02_invalid_update_rejected(self):
        self.service.insert_records(academic_fixture())
        for value in (-1, 101, float('nan'), float('inf'), True, 'x'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.service.update_grade(1, 'A', value)
        self.assertEqual(self.service.load_primary_records()[0].nilai, 90)

    # ---- TC03: constraint SQL menolak duplikat dan FK tidak valid ----
    def test_tc03_sql_constraints(self):
        self.service.insert_records(academic_fixture())
        statements = {
            'NIM duplikat': "INSERT INTO students (id, nim, nama, program_studi) VALUES (99, '001', 'Dup', 'TI')",
            'pasangan nilai duplikat': "INSERT INTO grades (id, student_id, course_id, nilai) VALUES (99, 1, 1, 50)",
            'FK mahasiswa tidak ada': "INSERT INTO grades (id, student_id, course_id, nilai) VALUES (100, 999, 1, 50)",
            'FK mata kuliah tidak ada': "INSERT INTO grades (id, student_id, course_id, nilai) VALUES (101, 1, 999, 50)",
            'nilai di luar rentang': "INSERT INTO grades (id, student_id, course_id, nilai) VALUES (102, 2, 2, 150)",
            'SKS 0': "INSERT INTO courses (id, kode_mk, nama_mk, sks) VALUES (50, 'Z', 'Z', 0)",
        }
        for name, statement in statements.items():
            with self.subTest(case=name), self.assertRaises(sqlite3.IntegrityError):
                self.sql(statement)
        self.assertEqual(self.count('grades'), 3)

    def test_tc03_constraint_failure_rolls_back_whole_batch(self):
        self.service.insert_records(academic_fixture())
        batch = [
            GradeRecord(10, 3, 'Cici', '003', 'TI', 'A', 'Algoritma', 3, 80),
            GradeRecord(11, 4, 'Dedi', '001', 'TI', 'A', 'Algoritma', 3, 75),  # NIM milik mahasiswa 1
        ]
        self.assertTrue(validate_records(batch).valid)  # lolos validator, ditolak constraint SQL
        with self.assertRaises(sqlite3.IntegrityError):
            self.service.insert_records(batch)
        self.assertEqual(self.count('students'), 2)
        self.assertEqual(self.count('grades'), 3)

    def test_identity_conflict_rejected(self):
        self.service.insert_records(academic_fixture())
        clash = [GradeRecord(10, 1, 'Ana Lain', '001', 'TI', 'C', 'Jaringan', 3, 80)]
        with self.assertRaises(ValueError):
            self.service.insert_records(clash)
        self.assertEqual(self.count('grades'), 3)

    # ---- CRUD ----
    def test_update_and_delete(self):
        self.service.insert_records(academic_fixture())
        self.service.update_grade(1, 'A', 95.5)
        self.assertEqual(self.service.load_primary_records()[0].nilai, 95.5)
        self.service.delete_grade(1, 'B')
        self.assertEqual(self.count('grades'), 2)
        self.service.delete_student(2)
        self.assertEqual((self.count('students'), self.count('grades')), (1, 1))
        with self.assertRaises(LookupError):
            self.service.update_grade(2, 'A', 50)
        with self.assertRaises(LookupError):
            self.service.delete_student(2)

    def test_replace_all_replaces_everything(self):
        self.service.insert_records(academic_fixture())
        records = self.main_dataset()
        self.assertEqual(self.count('grades'), 2500)
        self.assertEqual(self.service.load_primary_records(), records)

    # ---- snapshot, manifest, versi ----
    def test_publish_manifest_and_version_registration(self):
        records = self.main_dataset()
        manifest = self.service.publish_snapshot(seed=42)
        path = self.service.snapshot_path(manifest.version)
        self.assertEqual((manifest.version, manifest.record_count, manifest.seed), (1, 2500, 42))
        self.assertEqual(manifest.byte_size, path.stat().st_size)
        self.assertEqual(manifest.sha256, hashlib.sha256(path.read_bytes()).hexdigest())
        row = self.sql('SELECT version, seed, record_count, sha256 FROM dataset_versions')[0]
        self.assertEqual(tuple(row), (1, 42, 2500, manifest.sha256))
        self.assertTrue(self.service.verify_snapshot(1))
        db = sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro', uri=True)
        try:
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(tuple(db.execute('SELECT * FROM snapshot_manifest').fetchone()), (1, 2500, 42))
        finally:
            db.close()
        self.assertEqual(tables, {'students', 'courses', 'grades', 'snapshot_manifest'})
        self.assertEqual(self.service.load_records(1), records)

    def test_load_records_student_filter(self):
        records = self.main_dataset()
        self.service.publish_snapshot(seed=42)
        wanted = [r for r in records if r.student_id in (1, 3)]
        self.assertEqual(self.service.load_records(1, [3, 1, 3]), wanted)
        self.assertEqual(len(wanted), 10)
        self.assertEqual(self.service.load_records(1, []), [])
        with self.assertRaises(ValueError):
            self.service.load_records(1, ['1'])

    def test_unknown_version(self):
        with self.assertRaises(KeyError):
            self.service.load_records(99)

    # ---- TC19: snapshot lama tidak berubah saat primary diperbarui ----
    def test_tc19_snapshot_stays_same_while_primary_changes(self):
        original = self.main_dataset()
        v1 = self.service.publish_snapshot(seed=42)
        target = original[0]
        self.service.update_grade(target.student_id, target.kode_mk, 12.34)
        self.assertEqual(self.service.load_primary_records()[0].nilai, 12.34)
        self.assertEqual(self.service.load_records(v1.version), original)  # v1 tetap sama
        self.assertTrue(self.service.verify_snapshot(v1.version))
        v2 = self.service.publish_snapshot(seed=42)
        self.assertEqual(v2.version, 2)
        self.assertNotEqual(v2.sha256, v1.sha256)
        self.assertEqual(self.service.load_records(2)[0].nilai, 12.34)
        self.assertEqual(self.service.load_records(1), original)

    # ---- dataset utama harus lengkap sebelum publish ----
    def test_incomplete_dataset_is_not_published(self):
        self.service.insert_records(academic_fixture())
        with self.assertRaises(DatasetIncompleteError):
            self.service.publish_snapshot()
        self.assertEqual(self.count('dataset_versions'), 0)
        self.assertEqual(list(self.service.snapshot_dir.iterdir()), [])
        relaxed = DataService(self.writer, storage=self.root, strict_main_dataset=False)
        manifest = relaxed.publish_snapshot()
        self.assertEqual(manifest.record_count, 3)
        self.assertEqual(relaxed.load_records(manifest.version), academic_fixture())

    def test_main_dataset_missing_one_course_is_rejected(self):
        records = self.main_dataset()
        self.service.delete_grade(records[0].student_id, records[0].kode_mk)
        with self.assertRaises(DatasetIncompleteError):
            self.service.publish_snapshot()
        self.assertEqual(self.count('dataset_versions'), 0)

    def test_review_r1_strict_mutation_ids(self):
        records = academic_fixture()
        self.service.insert_records(records)
        for invalid in (True, False, '1', 1.0, 0, -1):
            for operation in (lambda: self.service.update_grade(invalid, 'A', 12),
                              lambda: self.service.delete_grade(invalid, 'A'),
                              lambda: self.service.delete_student(invalid)):
                with self.subTest(value=invalid), self.assertRaises(ValueError):
                    operation()
                self.assertEqual(self.service.load_primary_records(), records)

    def test_review_r2_orphan_does_not_block_publish(self):
        records = self.main_dataset()
        orphan = self.service.snapshot_dir / 'dataset_v1.db'
        self.service._build_snapshot(orphan, records, 1, 42)
        before = hashlib.sha256(orphan.read_bytes()).hexdigest()
        published = self.service.publish_snapshot(42)
        self.assertEqual(published.version, 2)
        self.assertEqual(hashlib.sha256(orphan.read_bytes()).hexdigest(), before)
        self.assertEqual(self.service.load_records(2), records)

    def test_review_r3_concurrent_publishers(self):
        from concurrent.futures import ThreadPoolExecutor
        self.main_dataset()
        other = DataService(self.writer, storage=self.root)
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(service.publish_snapshot, 42) for service in (self.service, other)]
            manifests = [future.result(timeout=10) for future in futures]
        self.assertEqual({manifest.version for manifest in manifests}, {1, 2})
        for manifest in manifests:
            self.assertTrue(self.service.verify_snapshot(manifest.version))


if __name__ == '__main__':
    unittest.main()
