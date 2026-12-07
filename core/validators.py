"""Strict academic validation; no database side effects."""
import math
from core.models import ValidationReport, ValidationError

def validate_records(records):
    errors, pairs, numbers, students, nims, courses = [], set(), set(), {}, {}, {}
    for row, r in enumerate(records):
        def reject(field, message):
            errors.append(ValidationError(row, field, 'INVALID_DATA', message))
        for name in ('no', 'student_id', 'sks'):
            value = getattr(r, name)
            if type(value) is not int or value < 1 or (name == 'sks' and value > 6):
                reject(name, 'Expected positive integer; SKS 1–6')
        for name in ('nama', 'nim', 'program_studi', 'kode_mk', 'nama_mk'):
            value = getattr(r, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                reject(name, 'Expected nonempty trimmed string')
        if type(r.nilai) not in (int, float) or not math.isfinite(r.nilai) or not 0 <= r.nilai <= 100:
            reject('nilai', 'Expected finite score 0–100')
        if r.no in numbers or (r.student_id, r.kode_mk) in pairs:
            reject('no', 'Duplicate record or student/course pair')
        numbers.add(r.no)
        pairs.add((r.student_id, r.kode_mk))
        identity = (r.nim, r.nama, r.program_studi)
        if r.student_id in students and students[r.student_id] != identity:
            reject('student_id', 'Inconsistent student identity')
        if r.nim in nims and nims[r.nim] != r.student_id:
            reject('nim', 'NIM belongs to another student')
        if r.kode_mk in courses and courses[r.kode_mk] != (r.nama_mk, r.sks):
            reject('kode_mk', 'Inconsistent course')
        students[r.student_id], nims[r.nim] = identity, r.student_id
        courses[r.kode_mk] = (r.nama_mk, r.sks)
    rejected = {e.row for e in errors}
    return ValidationReport(not errors, len(records) - len(rejected), errors)
