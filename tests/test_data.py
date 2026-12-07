"""Gina executable acceptance gates; missing implementation must fail."""
import unittest
from data_management import generator
from core.validators import validate_records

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
