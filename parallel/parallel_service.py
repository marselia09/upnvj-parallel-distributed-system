
"""Version-bound service for sequential, multiprocessing, and benchmarking."""

from parallel.sequential import run_sequential
from parallel.multiprocessing_engine import run_parallel
from parallel.benchmark import run_benchmark_records
from config.settings import load_rules


class ParallelService:
    """Coordinate execution engines using an immutable dataset version."""

    def __init__(self, data_service, rules=None):
        self.data_service = data_service
        self.rules = rules if rules is not None else load_rules()

    def run_engine(self, version, mode="sequential", workers=1):
        if mode not in ("sequential", "multiprocessing"):
            raise ValueError(f"Unsupported execution mode: {mode}")

        if mode == "multiprocessing":
            if type(workers) is not int or workers < 1:
                raise ValueError("workers must be a positive integer")

        records = self.data_service.load_records(version)

        if mode == "sequential":
            return run_sequential(records, self.rules)

        return run_parallel(records, self.rules, workers)

    def run_benchmark(self, version, workers, repeats=5):
        if not isinstance(workers, (list, tuple)) or not workers:
            raise ValueError("workers must be a non-empty list or tuple")

        if any(type(count) is not int or count < 1 for count in workers):
            raise ValueError("worker counts must be positive integers")

        if len(set(workers)) != len(workers):
            raise ValueError("workers cannot contain duplicates")

        records = self.data_service.load_records(version)

        return run_benchmark_records(
            records=records,
            rules=self.rules,
            workers=workers,
            repeats=repeats,
        )