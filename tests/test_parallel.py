"""Member 3 acceptance: compare actual engines with manual oracle."""
import unittest
from parallel import sequential, multiprocessing_engine
from tests.fixtures import academic_fixture
from config.settings import load_rules
from core.grade_processor import process_partition
from core.reducer import reduce_results

class ParallelAcceptanceTests(unittest.TestCase):
    def engine(self, module, name):
        function = getattr(module, name, None)
        self.assertTrue(callable(function), f'TODO member 3: implement {module.__name__}.{name}')
        return function

    def assert_result(self, actual, expected):
        self.assertEqual(actual.ranking, expected.ranking)
        self.assertEqual(actual.record_count, expected.record_count)
        self.assertEqual(actual.grade_histogram, expected.grade_histogram)
        self.assertEqual(actual.course_stats, expected.course_stats)
        self.assertEqual(actual.program_stats, expected.program_stats)
        self.assertEqual(len(actual.student_results), len(expected.student_results))
        for result, oracle in zip(actual.student_results, expected.student_results):
            for field in ('student_id', 'nim', 'total_sks', 'total_courses', 'passed_courses'):
                self.assertEqual(getattr(result, field), getattr(oracle, field))
            self.assertAlmostEqual(result.gpa, oracle.gpa, delta=1e-9)
            self.assertAlmostEqual(result.average_score, oracle.average_score, delta=1e-9)

    def test_sequential_fixture(self):
        run = self.engine(sequential, 'run_sequential')
        records, rules = academic_fixture(), load_rules()
        self.assert_result(run(records, rules), reduce_results([process_partition(records, rules)]))

    def test_tc05_pool_2_4_8(self):
        run = self.engine(multiprocessing_engine, 'run_parallel')
        records, rules = academic_fixture(), load_rules()
        oracle = reduce_results([process_partition(records, rules)])
        for workers in (2, 4, 8):
            with self.subTest(workers=workers):
                self.assert_result(run(records, rules, workers), oracle)

    def test_empty_input(self):
        run = self.engine(multiprocessing_engine, 'run_parallel')
        rules = load_rules()
        self.assert_result(run([], rules, 2), reduce_results([]))

    def test_invalid_worker_count(self):
        run = self.engine(multiprocessing_engine, 'run_parallel')
        for workers in (0, -1, True, 1.5):
            with self.subTest(workers=workers), self.assertRaises(ValueError):
                run(academic_fixture(), load_rules(), workers)
