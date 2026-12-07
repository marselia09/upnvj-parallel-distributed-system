"""Foundation oracle tests for all consumers."""
import unittest
from dataclasses import replace
from tests.fixtures import academic_fixture
from core.grade_processor import process_partition, partition_students
from core.reducer import reduce_results
from core.validators import validate_records
from config.settings import load_rules

class ProcessingTests(unittest.TestCase):
    def test_grade_boundaries(self):
        base = academic_fixture()[0]
        for score, letter, weight in [(0,'E',0),(49.9,'E',0),(50,'D',1),
                (64.9,'D',1),(65,'C',2),(74.9,'C',2),(75,'B',3),
                (84.9,'B',3),(85,'A',4),(100,'A',4)]:
            with self.subTest(score=score):
                result = process_partition([replace(base, nilai=score)], load_rules())
                self.assertEqual(result.grade_histogram[letter], 1)
                self.assertEqual(result.student_results[0].gpa, weight)
                self.assertEqual(result.student_results[0].passed_courses, int(score >= 65))

    def test_invalid_fields(self):
        base = academic_fixture()[0]
        for change in [dict(sks=0),dict(sks=True),dict(nilai=float('inf')),
                       dict(nama=''),dict(nim=' 001'),dict(student_id=True)]:
            with self.subTest(change=change):
                self.assertFalse(validate_records([replace(base, **change)]).valid)

    def test_partition_keeps_students_together(self):
        records = academic_fixture()
        parts = partition_students(records, 4)
        self.assertEqual(sum(map(len, parts)), len(records))
        for student_id in {r.student_id for r in records}:
            self.assertEqual(sum(any(r.student_id == student_id for r in p) for p in parts), 1)

    def test_tie_break_and_sum_count_not_mean_of_means(self):
        base = academic_fixture()[0]
        records = [replace(base, nilai=85), replace(base, no=2, student_id=2,
                   nama='Budi', nim='002', nilai=85)]
        result = reduce_results([process_partition(p, load_rules())
                                 for p in partition_students(records, 2)])
        self.assertEqual(result.ranking, [1, 2])
        self.assertEqual(result.course_stats['A'].sum, 170)
        self.assertEqual(result.course_stats['A'].count, 2)

    def test_empty_input(self):
        self.assertEqual(reduce_results([process_partition([], load_rules())]), reduce_results([]))

    def test_unequal_partition_statistics(self):
        parts = partition_students(academic_fixture(), 2)
        result = reduce_results([process_partition(p, load_rules()) for p in parts])
        self.assertEqual(result.program_stats['TI'].sum, 245)
        self.assertEqual(result.program_stats['TI'].count, 3)
        self.assertAlmostEqual(result.program_stats['TI'].sum / 3, 245 / 3)
