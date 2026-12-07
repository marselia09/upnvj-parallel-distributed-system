import unittest

from parallel.metrics import (
    calculate_median,
    calculate_throughput,
    calculate_speedup,
    calculate_efficiency,
)


class MetricsTests(unittest.TestCase):

    def test_median(self):
        self.assertEqual(calculate_median([1, 2, 3, 4, 5]), 3)

    def test_throughput(self):
        self.assertEqual(calculate_throughput(2500, 5), 500)

    def test_throughput_zero_duration(self):
        self.assertIsNone(calculate_throughput(2500, 0))

    def test_speedup(self):
        self.assertEqual(calculate_speedup(10, 5), 2)

    def test_speedup_zero_parallel_time(self):
        self.assertIsNone(calculate_speedup(10, 0))

    def test_efficiency(self):
        self.assertEqual(calculate_efficiency(2, 4), 50)


if __name__ == "__main__":
    unittest.main()