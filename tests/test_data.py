"""Member 2 executable acceptance gates; missing implementation must fail."""
import unittest
from data_management import generator
from core.validators import validate_records

class DataAcceptanceTests(unittest.TestCase):
    def generate(self, count, seed):
        function = getattr(generator, 'generate_dataset', None)
        self.assertTrue(callable(function), 'TODO member 2: implement generate_dataset(record_count, seed)')
        return function(count, seed)

    def test_tc01_seed_and_exact_count(self):
        first = self.generate(1000, 42)
        self.assertEqual(len(first), 1000)
        self.assertEqual(first, self.generate(1000, 42))
        self.assertTrue(validate_records(first).valid)

    def test_empty_dataset(self):
        self.assertEqual(self.generate(0, 42), [])

    def test_invalid_record_count(self):
        for count in (-1, True, 1.5):
            with self.subTest(count=count), self.assertRaises(ValueError):
                self.generate(count, 42)
