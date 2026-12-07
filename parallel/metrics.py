
"""Metrics calculation for reproducible benchmark results."""

import platform
import statistics
import sys
import os

from core.models import BenchmarkReport


def calculate_median(values):
    """Return median of timing values."""
    if not values:
        raise ValueError("values cannot be empty")

    return statistics.median(values)


def calculate_throughput(record_count, elapsed_s):
    """Return processed records per second."""
    if record_count < 0:
        raise ValueError("record_count cannot be negative")

    if elapsed_s < 0:
        raise ValueError("elapsed_s cannot be negative")

    if elapsed_s == 0:
        return None

    return record_count / elapsed_s


def calculate_speedup(sequential_time, parallel_time):
    """Return sequential time divided by parallel time."""
    if sequential_time < 0 or parallel_time < 0:
        raise ValueError("timings cannot be negative")

    if parallel_time == 0:
        return None

    return sequential_time / parallel_time


def calculate_efficiency(speedup, workers):
    """Return parallel efficiency as a percentage."""
    if type(workers) is not int or workers < 1:
        raise ValueError("workers must be a positive integer")

    if speedup is None:
        return None

    return (speedup / workers) * 100


def get_environment():
    """Return reproducibility information about the benchmark machine."""
    return {
        "python_version": sys.version,
        "python_implementation": platform.python_implementation(),
        "operating_system": platform.system(),
        "operating_system_release": platform.release(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
    }


def build_benchmark_report(raw_runs):
    """
    Build BenchmarkReport from raw benchmark measurements.

    Each raw run must contain:
    mode, workers, record_count, elapsed_s, read_s, write_s.

    mode must be 'sequential' or 'multiprocessing'.
    """
    if not raw_runs:
        raise ValueError("raw_runs cannot be empty")

    grouped = {}

    for run in raw_runs:
        mode = run["mode"]
        workers = run["workers"]

        if mode == "sequential":
            key = "sequential"
        elif mode == "multiprocessing":
            if type(workers) is not int or workers < 1:
                raise ValueError("multiprocessing workers must be positive")
            key = f"multiprocessing_{workers}"
        else:
            raise ValueError(f"Unsupported benchmark mode: {mode}")

        grouped.setdefault(key, []).append(run)

    if "sequential" not in grouped:
        raise ValueError("Sequential benchmark results are required")

    medians = {}

    for key, runs in grouped.items():
        medians[key] = {
            "elapsed_s": calculate_median(
                [run["elapsed_s"] for run in runs]
            ),
            "read_s": calculate_median(
                [run["read_s"] for run in runs]
            ),
            "write_s": calculate_median(
                [run["write_s"] for run in runs]
            ),
        }

    sequential_time = medians["sequential"]["elapsed_s"]

    speedup = {}
    throughput = {}
    efficiency = {}

    for key, values in medians.items():
        record_count = grouped[key][0]["record_count"]

        throughput[key] = calculate_throughput(
            record_count,
            values["elapsed_s"],
        )

        if key == "sequential":
            continue

        workers = grouped[key][0]["workers"]

        speedup[key] = calculate_speedup(
            sequential_time,
            values["elapsed_s"],
        )

        efficiency[key] = calculate_efficiency(
            speedup[key],
            workers,
        )

    return BenchmarkReport(
        raw_runs=raw_runs,
        medians=medians,
        speedup=speedup,
        throughput=throughput,
        efficiency=efficiency,
        environment=get_environment(),
    )