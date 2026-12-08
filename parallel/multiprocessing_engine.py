
"""Multiprocessing engine using spawn and shared core logic."""

import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor

from core.grade_processor import partition_students, process_partition
from core.reducer import reduce_results


def run_parallel(records, rules, workers):
    """
    Process grade records using multiple worker processes.

    Args:
        records: List of GradeRecord.
        rules: Centralized grading rules.
        workers: Number of worker processes.

    Returns:
        FinalResult containing aggregated academic statistics.
    """
    if type(workers) is not int or workers < 1:
        raise ValueError("workers must be a positive integer")

    if not records:
        return reduce_results([])

    partitions = partition_students(records, workers)

    # Empty partitions do not need to be submitted to the pool.
    partitions = [part for part in partitions if part]

    context = mp.get_context("spawn")

    with ProcessPoolExecutor(
        max_workers=workers,
        mp_context=context,
    ) as executor:
        futures = [
            executor.submit(process_partition, part, rules)
            for part in partitions
        ]

        results = [future.result() for future in futures]

    return reduce_results(results)