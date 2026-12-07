"""Pure shared algorithm; top-level functions support spawn workers."""
from collections import defaultdict
from core.models import StudentResult, PartitionResult, SumCount
from core.validators import validate_records

def partition_students(records, parts):
    if type(parts) is not int or parts < 1:
        raise ValueError('parts must be a positive integer')
    groups = defaultdict(list)
    for record in records:
        groups[record.student_id].append(record)
    partitions = [[] for _ in range(parts)]
    for student_id in sorted(groups):
        target = min(range(parts), key=lambda i: (len(partitions[i]), i))
        partitions[target].extend(groups[student_id])
    return partitions

def process_partition(records, rules):
    report = validate_records(records)
    if not report.valid:
        raise ValueError(report.errors)
    groups = defaultdict(list)
    histogram = dict.fromkeys('ABCDE', 0)
    courses, programs = {}, {}
    for r in records:
        groups[r.student_id].append(r)
        letter = next(b[1] for b in rules.bands if r.nilai >= b[0])
        histogram[letter] += 1
        for stats, key in ((courses, r.kode_mk), (programs, r.program_studi)):
            old = stats.get(key, SumCount())
            stats[key] = SumCount(old.sum + r.nilai, old.count + 1)
    results = []
    for student_id, rows in groups.items():
        credits = sum(r.sks for r in rows)
        weighted = sum(next(b[2] for b in rules.bands if r.nilai >= b[0]) * r.sks for r in rows)
        results.append(StudentResult(student_id, rows[0].nim, credits, len(rows),
            sum(r.nilai for r in rows) / len(rows), weighted / credits,
            sum(r.nilai >= rules.pass_score for r in rows)))
    return PartitionResult(sorted(results, key=lambda r: r.nim), len(records), histogram, courses, programs)
