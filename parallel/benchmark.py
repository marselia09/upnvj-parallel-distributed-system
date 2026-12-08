
"""Reproducible benchmark for sequential and multiprocessing engines."""

import csv
import time
import math
from dataclasses import asdict
from pathlib import Path

from config.settings import load_rules
from data_management.generator import generate_dataset
from parallel.sequential import run_sequential
from parallel.multiprocessing_engine import run_parallel
from parallel.metrics import build_benchmark_report


DEFAULT_WORKERS = (2, 4, 8)
DEFAULT_REPEATS = 5


def _measure(function):
    """Measure execution time of one engine run."""
    start = time.perf_counter()
    result = function()
    elapsed = time.perf_counter() - start
    return result, elapsed

def assert_equivalent(actual, expected):
    """Reject incorrect outputs before treating their timing as a valid experiment."""
    def compare(left, right):
        if isinstance(left, dict) and isinstance(right, dict):
            return left.keys() == right.keys() and all(compare(left[key], right[key]) for key in left)
        if isinstance(left, list) and isinstance(right, list):
            return len(left) == len(right) and all(compare(a, b) for a, b in zip(left, right))
        if isinstance(left, float) or isinstance(right, float):
            return math.isclose(left, right, rel_tol=1e-12, abs_tol=1e-9)
        return left == right
    if not compare(asdict(actual), asdict(expected)):
        raise ValueError('Benchmark engine output differs from sequential baseline')


def run_benchmark_records(
    records,
    rules,
    workers=None,
    repeats=DEFAULT_REPEATS,
):
    """
    Benchmark sequential and multiprocessing engines.

    Returns a BenchmarkReport based on repeated raw measurements.
    """
    if type(repeats) is not int or repeats < 1:
        raise ValueError("repeats must be a positive integer")

    if workers is None:
        workers = DEFAULT_WORKERS
    else:
        workers = tuple(workers)

    if not workers:
        raise ValueError("workers cannot be empty")

    if len(set(workers)) != len(workers):
        raise ValueError("worker counts cannot contain duplicates")

    for count in workers:
        if type(count) is not int or count < 1:
            raise ValueError("worker counts must be positive integers")

    raw_runs = []

    configurations = [
        ("sequential", 1, lambda: run_sequential(records, rules))
    ]

    for count in workers:
        configurations.append(
            (
                "multiprocessing",
                count,
                lambda count=count: run_parallel(records, rules, count),
            )
        )

    baseline = None
    for repeat_no in range(1, repeats + 1):
        for mode, worker_count, execute in configurations:
            result, elapsed = _measure(execute)

            if result.record_count != len(records):
                raise RuntimeError(
                    f"Incomplete result for {mode}, workers={worker_count}"
                )

            if baseline is None:
                baseline = result
            else:
                assert_equivalent(result, baseline)

            raw_runs.append({
                "mode": mode,
                "workers": worker_count,
                "repeat_no": repeat_no,
                "record_count": len(records),
                "elapsed_s": elapsed,
                "read_s": 0.0,
                "write_s": 0.0,
            })

    return build_benchmark_report(raw_runs)


def run_generated_benchmark(
    record_count=2500,
    seed=42,
    workers=None,
    repeats=DEFAULT_REPEATS,
):
    """Generate a deterministic synthetic dataset and benchmark it."""
    records = generate_dataset(record_count, seed)
    rules = load_rules()

    return run_benchmark_records(
        records=records,
        rules=rules,
        workers=workers,
        repeats=repeats,
    )


def save_raw_csv(report, output_path):
    """Save raw benchmark measurements to CSV."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not report.raw_runs:
        raise ValueError("No raw benchmark data to save")

    fieldnames = list(report.raw_runs[0].keys())

    with output_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(report.raw_runs)

    return output_path
