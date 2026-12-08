
"""Tests for the version-bound ParallelService."""

import unittest
from unittest.mock import Mock, patch

from parallel.parallel_service import ParallelService


class ParallelServiceTests(unittest.TestCase):

    def setUp(self):
        self.records = [Mock() for _ in range(5)]

        self.data_service = Mock()
        self.data_service.load_records.return_value = self.records

        self.service = ParallelService(
            data_service=self.data_service
        )

    def test_loads_records_from_requested_version(self):
        with patch(
            "parallel.parallel_service.run_sequential"
        ) as engine:
            self.service.run_engine(
                version=1,
                mode="sequential",
            )

        self.data_service.load_records.assert_called_once_with(1)
        engine.assert_called_once_with(
            self.records,
            self.service.rules,
        )

    def test_sequential_engine(self):
        expected = Mock()

        with patch(
            "parallel.parallel_service.run_sequential",
            return_value=expected,
        ) as engine:
            result = self.service.run_engine(
                version=1,
                mode="sequential",
            )

        self.assertIs(result, expected)
        engine.assert_called_once_with(
            self.records,
            self.service.rules,
        )

    def test_multiprocessing_engine(self):
        expected = Mock()

        with patch(
            "parallel.parallel_service.run_parallel",
            return_value=expected,
        ) as engine:
            result = self.service.run_engine(
                version=1,
                mode="multiprocessing",
                workers=4,
            )

        self.assertIs(result, expected)
        engine.assert_called_once_with(
            self.records,
            self.service.rules,
            4,
        )

    def test_unsupported_engine_mode(self):
        with self.assertRaises(ValueError):
            self.service.run_engine(
                version=1,
                mode="unknown",
            )

    def test_benchmark_uses_snapshot_records(self):
        expected = Mock()

        with patch(
            "parallel.parallel_service.run_benchmark_records",
            return_value=expected,
        ) as benchmark:
            result = self.service.run_benchmark(
                version=1,
                workers=[2, 4, 8],
                repeats=5,
            )

        self.assertIs(result, expected)
        self.data_service.load_records.assert_called_once_with(1)

        benchmark.assert_called_once_with(
            records=self.records,
            rules=self.service.rules,
            workers=[2, 4, 8],
            repeats=5,
        )

    def test_empty_workers_rejected(self):
        with self.assertRaises(ValueError):
            self.service.run_benchmark(
                version=1,
                workers=[],
            )

    def test_duplicate_workers_rejected(self):
        with self.assertRaises(ValueError):
            self.service.run_benchmark(
                version=1,
                workers=[2, 4, 4],
            )


if __name__ == "__main__":
    unittest.main()