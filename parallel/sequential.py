
"""Sequential processing engine using shared core logic."""

from core.grade_processor import process_partition
from core.reducer import reduce_results


def run_sequential(records, rules):
    """
    Process all grade records sequentially.

    Args:
        records: List of GradeRecord.
        rules: Centralized grading rules.

    Returns:
        FinalResult containing aggregated student and academic statistics.
    """
    partition_result = process_partition(records, rules)

    return reduce_results([partition_result])