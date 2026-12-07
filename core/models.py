"""Picklable DTOs shared by all execution engines (contract v1)."""
from dataclasses import dataclass, field, asdict
import hashlib
import json
import math

@dataclass(frozen=True)
class GradeRecord:
    no: int
    student_id: int
    nama: str
    nim: str
    program_studi: str
    kode_mk: str
    nama_mk: str
    sks: int
    nilai: float

@dataclass(frozen=True)
class GradingRules:
    bands: tuple
    pass_score: float

    def __post_init__(self):
        if tuple(b[1] for b in self.bands) != tuple('ABCDE'):
            raise ValueError('Expected descending A–E bands')
        thresholds = [b[0] for b in self.bands]
        numbers = thresholds + [b[2] for b in self.bands] + [self.pass_score]
        if any(type(n) not in (int, float) or not math.isfinite(n) for n in numbers):
            raise ValueError('Rules must contain finite numbers')
        if thresholds != sorted(set(thresholds), reverse=True) or thresholds[-1] != 0:
            raise ValueError('Thresholds must descend to zero')
        if not all(0 <= n <= 100 for n in thresholds + [self.pass_score]):
            raise ValueError('Threshold outside score range')
        if not all(0 <= b[2] <= 4 for b in self.bands):
            raise ValueError('Weight outside GPA range')

    @property
    def rules_hash(self):
        raw = json.dumps(asdict(self), sort_keys=True, separators=(',', ':'), allow_nan=False)
        return hashlib.sha256(raw.encode()).hexdigest()

@dataclass(frozen=True)
class StudentResult:
    student_id: int
    nim: str
    total_sks: int
    total_courses: int
    average_score: float
    gpa: float
    passed_courses: int

@dataclass(frozen=True)
class SumCount:
    sum: float = 0
    count: int = 0

@dataclass(frozen=True)
class PartitionResult:
    student_results: list[StudentResult]
    processed_records: int
    grade_histogram: dict[str, int]
    course_stats: dict[str, SumCount]
    program_stats: dict[str, SumCount]

@dataclass(frozen=True)
class FinalResult:
    student_results: list[StudentResult]
    grade_histogram: dict[str, int]
    course_stats: dict[str, SumCount]
    program_stats: dict[str, SumCount]
    ranking: list[int]
    record_count: int

@dataclass(frozen=True)
class ValidationError:
    row: int
    field: str
    code: str
    message: str

@dataclass(frozen=True)
class ValidationReport:
    valid: bool
    accepted_count: int
    errors: list[ValidationError] = field(default_factory=list)

@dataclass(frozen=True)
class DatasetManifest:
    version: int
    record_count: int
    byte_size: int
    sha256: str
    seed: int | None

@dataclass(frozen=True)
class BenchmarkReport:
    raw_runs: list
    medians: dict
    speedup: dict
    throughput: dict
    efficiency: dict
    environment: dict

@dataclass(frozen=True)
class JobStatus:
    job_id: str
    status: str
    progress: float
    version: int
    error: str | None
    result_available: bool

@dataclass(frozen=True)
class SyncReport:
    node_id: str
    version: int
    status: str
    checksum: str | None
