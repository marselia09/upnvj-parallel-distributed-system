"""Repository boundary to be implemented with the data/snapshot owner."""
from typing import Protocol
from core.models import GradeRecord

class SnapshotRepository(Protocol):
    def load_records(self, version: int, student_ids: list[int] | None = None) -> list[GradeRecord]:
        """Read the immutable snapshot identified by version, never live primary."""
        ...
