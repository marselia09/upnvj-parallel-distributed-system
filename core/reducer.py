"""Merge sums/counts, then compute a deterministic global ranking."""
from core.models import FinalResult, SumCount

def reduce_results(parts):
    students, histogram, courses, programs = [], dict.fromkeys('ABCDE', 0), {}, {}
    ids, nims, count = set(), set(), 0
    for part in parts:
        if part.processed_records != sum(s.total_courses for s in part.student_results):
            raise ValueError('Partition record count mismatch')
        if sum(part.grade_histogram.values()) != part.processed_records:
            raise ValueError('Partition histogram mismatch')
        for student in part.student_results:
            if student.student_id in ids or student.nim in nims:
                raise ValueError('Student split across partitions or duplicate task result')
            ids.add(student.student_id)
            nims.add(student.nim)
            students.append(student)
        count += part.processed_records
        for letter in histogram:
            histogram[letter] += part.grade_histogram[letter]
        for target, source in ((courses, part.course_stats), (programs, part.program_stats)):
            for key, value in source.items():
                old = target.get(key, SumCount())
                target[key] = SumCount(old.sum + value.sum, old.count + value.count)
    ranking = [s.student_id for s in sorted(students, key=lambda s: (-s.gpa, s.nim))]
    return FinalResult(sorted(students, key=lambda s: s.nim), histogram, courses, programs, ranking, count)
