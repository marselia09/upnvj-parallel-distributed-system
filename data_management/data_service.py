"""Layanan data akademik (Gina): CRUD lewat single writer, snapshot immutable,
dan pembacaan snapshot (SnapshotRepository.load_records).

Pemakaian (wiring coordinator):
    writer = SingleWriter(storage / "primary.db")
    data = DataService(writer)                       # buat schema akademik di primary
    app = CoordinatorApplication(writer, data.load_records)
    data.register_version = app.register_version    # opsional; default mencatat sendiri

Semua penulisan primary lewat writer (satu transaksi per operasi, rollback
penuh bila gagal). Job memakai load_records(version) -> snapshot immutable,
tidak pernah primary live.
"""
import hashlib
import math
import os
import sqlite3
import stat
import threading
from uuid import uuid4
from datetime import datetime, timezone
from pathlib import Path

from core.models import DatasetManifest, GradeRecord
from core.validators import validate_records
from data_management.seed import apply_schema, insert_academic, schema_statements

EXPECTED_STUDENTS = 500
EXPECTED_COURSES = 5
_ID_CHUNK = 500
_PUBLISH_LOCKS = {}
_LOCK_GUARD = threading.Lock()

# Urutan kolom = urutan field GradeRecord.
RECORDS_SQL = (
    "SELECT g.id, g.student_id, s.nama, s.nim, s.program_studi, "
    "c.kode_mk, c.nama_mk, c.sks, g.nilai "
    "FROM grades g JOIN students s ON s.id = g.student_id "
    "JOIN courses c ON c.id = g.course_id"
)


class DataValidationError(ValueError):
    """Batch ditolak validator; tidak ada yang ditulis ke database."""

    def __init__(self, report):
        first = report.errors[0] if report.errors else None
        detail = f"baris {first.row}, {first.field}: {first.message}" if first else "tidak valid"
        super().__init__(f"{len(report.errors)} error validasi ({detail})")
        self.report = report


class DatasetIncompleteError(ValueError):
    """Dataset bukan dataset utama yang lengkap (500 mahasiswa x 5 mata kuliah)."""


def validate_main_dataset(records, students=EXPECTED_STUDENTS, courses=EXPECTED_COURSES):
    """Validasi kelengkapan dataset utama sebelum publish (INTEGRATION.md)."""
    report = validate_records(records)
    if not report.valid:
        raise DataValidationError(report)
    codes = {r.kode_mk for r in records}
    per_student = {}
    for r in records:
        per_student.setdefault(r.student_id, set()).add(r.kode_mk)
    problems = []
    if len(per_student) != students:
        problems.append(f"{len(per_student)} mahasiswa (harus {students})")
    if len({r.nim for r in records}) != students:
        problems.append(f"{len({r.nim for r in records})} NIM unik (harus {students})")
    if len(codes) != courses:
        problems.append(f"{len(codes)} mata kuliah (harus {courses})")
    if len(records) != students * courses:
        problems.append(f"{len(records)} record nilai (harus {students * courses})")
    incomplete = sum(1 for ks in per_student.values() if ks != codes)
    if incomplete:
        problems.append(f"{incomplete} mahasiswa tidak memiliki seluruh mata kuliah")
    if problems:
        raise DatasetIncompleteError("Dataset utama tidak lengkap: " + "; ".join(problems))


def _utc_now():
    return datetime.now(timezone.utc).isoformat()


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _remove_snapshot(path):
    try:
        os.chmod(path, stat.S_IWRITE)
        Path(path).unlink(missing_ok=True)
    except OSError:
        pass


def _check_nilai(nilai):
    if type(nilai) not in (int, float) or not math.isfinite(nilai) or not 0 <= nilai <= 100:
        raise ValueError("nilai harus bilangan hingga 0-100")

def _check_student_id(student_id):
    if type(student_id) is not int or student_id < 1:
        raise ValueError('student_id harus integer positif, bukan bool')

def _check_course(code):
    if not isinstance(code, str) or not code or code != code.strip():
        raise ValueError('kode_mk harus string nonkosong tanpa spasi tepi')


class DataService:
    def __init__(self, writer, storage=None, register_version=None, strict_main_dataset=True):
        if storage is None:
            from config.settings import Settings
            storage = Settings().storage
        self.writer = writer
        self.storage = Path(storage)
        self.snapshot_dir = self.storage / "snapshots"
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        self.register_version = register_version
        self.strict_main_dataset = strict_main_dataset
        # One coordinator process per primary; all its service instances share this lock.
        with _LOCK_GUARD:
            self._publish_lock = _PUBLISH_LOCKS.setdefault(str(Path(writer.path).resolve()), threading.Lock())
        self.writer.submit(self._init_schema).result()

    # ---------- primary: schema dan CRUD (semua lewat single writer) ----------
    @staticmethod
    def _init_schema(db):
        for statement in schema_statements():
            db.execute(statement)

    @staticmethod
    def _validate(records):
        report = validate_records(records)
        if not report.valid:
            raise DataValidationError(report)

    def insert_records(self, records):
        """Tambah record nilai (mahasiswa/mata kuliah baru dibuat bila perlu).
        Divalidasi SEBELUM transaksi; satu batch = satu transaksi."""
        records = list(records)
        self._validate(records)

        def work(db):
            insert_academic(db, records)
            return len(records)
        return self.writer.submit(work).result()

    def replace_all(self, records):
        """Ganti seluruh data akademik primary dalam satu transaksi."""
        records = list(records)
        self._validate(records)

        def work(db):
            db.execute("DELETE FROM grades")
            db.execute("DELETE FROM students")
            db.execute("DELETE FROM courses")
            insert_academic(db, records)
            return len(records)
        return self.writer.submit(work).result()

    def update_grade(self, student_id, kode_mk, nilai):
        _check_student_id(student_id)
        _check_course(kode_mk)
        _check_nilai(nilai)

        def work(db):
            changed = db.execute(
                "UPDATE grades SET nilai=? WHERE student_id=? "
                "AND course_id=(SELECT id FROM courses WHERE kode_mk=?)",
                (nilai, student_id, kode_mk),
            ).rowcount
            if not changed:
                raise LookupError(f"nilai ({student_id}, {kode_mk}) tidak ditemukan")
            return changed
        return self.writer.submit(work).result()

    def delete_grade(self, student_id, kode_mk):
        _check_student_id(student_id)
        _check_course(kode_mk)
        def work(db):
            changed = db.execute(
                "DELETE FROM grades WHERE student_id=? "
                "AND course_id=(SELECT id FROM courses WHERE kode_mk=?)",
                (student_id, kode_mk),
            ).rowcount
            if not changed:
                raise LookupError(f"nilai ({student_id}, {kode_mk}) tidak ditemukan")
            return changed
        return self.writer.submit(work).result()

    def delete_student(self, student_id):
        _check_student_id(student_id)
        def work(db):
            db.execute("DELETE FROM grades WHERE student_id=?", (student_id,))
            changed = db.execute("DELETE FROM students WHERE id=?", (student_id,)).rowcount
            if not changed:
                raise LookupError(f"mahasiswa {student_id} tidak ditemukan")
            return changed
        return self.writer.submit(work).result()

    def count_records(self):
        return self.writer.submit(
            lambda db: db.execute("SELECT COUNT(*) FROM grades").fetchone()[0]
        ).result()

    def load_primary_records(self):
        """Baca data primary terkini (untuk publish/diagnostik; JANGAN untuk job)."""
        def work(db):
            return [GradeRecord(*row) for row in db.execute(RECORDS_SQL + " ORDER BY g.id")]
        return self.writer.submit(work).result()

    # ---------- snapshot immutable ----------
    def publish_snapshot(self, seed=None):
        """Buat snapshot akademik immutable + manifest, lalu daftarkan versinya.

        Urutan: validasi -> tulis file sementara -> integrity check -> hitung
        SHA-256 -> rename atomik -> read-only -> daftarkan versi. Bila pendaftaran
        gagal, file snapshot dihapus lagi.
        """
        if seed is not None and type(seed) is not int:
            raise ValueError("seed harus int atau None")
        with self._publish_lock:
            records = self.load_primary_records()
            if self.strict_main_dataset:
                validate_main_dataset(records)
            else:
                self._validate(records)
            version = self.writer.submit(
                lambda db: db.execute(
                    "SELECT COALESCE(MAX(version), 0) + 1 FROM dataset_versions"
                ).fetchone()[0]
            ).result()
            # Preserve orphan finals after a crash, skip their versions without clobbering.
            disk_versions = [int(path.stem.removeprefix('dataset_v'))
                             for path in self.snapshot_dir.glob('dataset_v*.db')
                             if path.stem.removeprefix('dataset_v').isdigit()]
            version = max([version - 1] + disk_versions) + 1
            final = self.snapshot_dir / f"dataset_v{version}.db"
            temp = final.with_name(final.name + f'.{uuid4()}.tmp')
            try:
                self._build_snapshot(temp, records, version, seed)
                digest, size = _sha256(temp), temp.stat().st_size
                os.replace(temp, final)
                os.chmod(final, stat.S_IREAD)
            except BaseException:
                temp.unlink(missing_ok=True)
                raise
            manifest = DatasetManifest(version, len(records), size, digest, seed)
            try:
                self._register(manifest, final)
            except BaseException:
                _remove_snapshot(final)
                raise
            return manifest

    @staticmethod
    def _build_snapshot(path, records, version, seed):
        db = sqlite3.connect(path)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            apply_schema(db, primary=False)
            db.execute(
                "CREATE TABLE snapshot_manifest ("
                "version INTEGER PRIMARY KEY, record_count INTEGER NOT NULL, seed INTEGER)"
            )
            with db:
                insert_academic(db, records)
                db.execute(
                    "INSERT INTO snapshot_manifest VALUES (?,?,?)",
                    (version, len(records), seed),
                )
            if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("integrity_check snapshot gagal")
            if db.execute("PRAGMA foreign_key_check").fetchall():
                raise RuntimeError("foreign_key_check snapshot gagal")
            if db.execute("SELECT COUNT(*) FROM grades").fetchone()[0] != len(records):
                raise RuntimeError("jumlah record snapshot tidak cocok")
        finally:
            db.close()

    def _register(self, manifest, path):
        if self.register_version is not None:
            self.register_version(
                manifest.version, path, manifest.record_count, manifest.sha256, manifest.seed
            )
            return
        self.writer.submit(lambda db: db.execute(
            "INSERT INTO dataset_versions VALUES (?,?,?,?,?,?)",
            (manifest.version, manifest.seed, manifest.record_count,
             manifest.sha256, str(path), _utc_now()),
        ).rowcount).result()

    def _version_row(self, version):
        if type(version) is not int:
            raise ValueError("version harus int")
        row = self.writer.submit(lambda db: (lambda r: None if r is None else (r[0], r[1]))(
            db.execute("SELECT snapshot_path, sha256 FROM dataset_versions WHERE version=?",
                       (version,)).fetchone())).result()
        if row is None:
            raise KeyError(f"dataset version {version}")
        return row

    def snapshot_path(self, version):
        return Path(self._version_row(version)[0])

    def verify_snapshot(self, version):
        """True bila SHA-256 file snapshot sama dengan yang tercatat saat publish."""
        path, digest = self._version_row(version)
        return Path(path).is_file() and _sha256(path) == digest

    # ---------- SnapshotRepository ----------
    def load_records(self, version, student_ids=None):
        """Baca record dari snapshot immutable `version` (urut menurut `no`)."""
        path = self.snapshot_path(version)
        ids = None
        if student_ids is not None:
            if any(type(i) is not int for i in student_ids):
                raise ValueError("student_ids harus list int")
            ids = sorted(set(student_ids))
            if not ids:
                return []
        db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
        try:
            if ids is None:
                rows = db.execute(RECORDS_SQL + " ORDER BY g.id").fetchall()
            else:
                rows = []
                for i in range(0, len(ids), _ID_CHUNK):
                    chunk = ids[i:i + _ID_CHUNK]
                    marks = ",".join("?" * len(chunk))
                    rows += db.execute(
                        f"{RECORDS_SQL} WHERE g.student_id IN ({marks})", chunk
                    ).fetchall()
                rows.sort(key=lambda row: row[0])
        finally:
            db.close()
        return [GradeRecord(*row) for row in rows]
