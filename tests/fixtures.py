"""Small hand-calculated oracle shared by module acceptance tests."""
from core.models import GradeRecord

def academic_fixture():
    return [
        GradeRecord(1, 1, 'Ana', '001', 'TI', 'A', 'Algoritma', 3, 90),
        GradeRecord(2, 1, 'Ana', '001', 'TI', 'B', 'Basis Data', 2, 70),
        GradeRecord(3, 2, 'Budi', '002', 'TI', 'A', 'Algoritma', 3, 85),
    ]
