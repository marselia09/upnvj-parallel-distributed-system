"""Version-bound service for sequential, multiprocessing, and benchmarking."""

from parallel.sequential import run_sequential
from parallel.multiprocessing_engine import run_parallel
from parallel.benchmark import run_benchmark_records
from config.settings import load_rules


class ParallelService:
    """Coordinate execution engines using an immutable dataset version."""

    def __init__(self, data_service, rules=None):
        """
        Args:
            data_service: Existing DataService instance.
            rules: Centralized grading rules. Loaded from config if omitted.
        """
        self.data_service = data_service
        self.rules = rules or load_rules()

    def run_engine(self, version, mode="sequential", workers=1):
        """
        Run one processing engine using records from a dataset version.

        Args:
            version: Immutable dataset snapshot version.
            mode: 'sequential' or 'multiprocessing'.
            workers: Number of worker processes for multiprocessing.

        Returns:
            FinalResult containing aggregated academic statistics.
        """
        records = self.data_service.load_records(version)

        if mode == "sequential":
            return run_sequential(records, self.rules)

        if mode == "multiprocessing":
            return run_parallel(records, self.rules, workers)

        raise ValueError(
            f"Unsupported execution mode: {mode}"
        )

    def run_benchmark(self, version, workers, repeats=5):
        """
        Benchmark sequential and multiprocessing using one dataset version.

        Returns:
            BenchmarkReport containing raw measurements and metrics.
        """
        if not isinstance(workers, (list, tuple)) or not workers:
            raise ValueError("workers must be a non-empty list or tuple")

        if len(set(workers)) != len(workers):
            raise ValueError("workers cannot contain duplicates")

        records = self.data_service.load_records(version)

        return run_benchmark_records(
            records=records,
            rules=self.rules,
            workers=workers,
            repeats=repeats,
        )