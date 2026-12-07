"""Katalog akademik reproducible dan pengisian database (kontrak v1).

Seluruh nama, NIM, dan nilai adalah SINTETIS. Daftar program studi mengacu pada
informasi publik UPNVJ: verifikasi ke situs resmi FIK UPNVJ, ubah PROGRAM_STUDI
bila perlu, lalu catat URL dan tanggal akses di laporan.
"""
from pathlib import Path
from typing import NamedTuple

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


class ProgramStudi(NamedTuple):
    kode: int    # 2 digit pada NIM sintetis
    nama: str
    bobot: int   # proporsi mahasiswa; 225:175:100 -> 500 mahasiswa = 225/175/100


class MataKuliah(NamedTuple):
    kode: str
    nama: str
    sks: int


PROGRAM_STUDI = (
    ProgramStudi(1, "Informatika (S1)", 225),
    ProgramStudi(2, "Sistem Informasi (S1)", 175),
    ProgramStudi(3, "Sistem Informasi (D3)", 100),
)

# Lima mata kuliah SIMULASI; kode "SIM..." menandakan bukan kode kurikulum asli.
MATA_KULIAH = (
    MataKuliah("SIM101", "Basis Data", 3),
    MataKuliah("SIM102", "Pemrograman Web", 3),
    MataKuliah("SIM103", "Struktur Data", 4),
    MataKuliah("SIM104", "Jaringan Komputer", 3),
    MataKuliah("SIM105", "Sistem Operasi", 3),
)

ANGKATAN = (2022, 2023, 2024, 2025)

NAMA_DEPAN = (
    "Ahmad", "Budi", "Citra", "Dewi", "Eko", "Fajar", "Gita", "Hana", "Indra",
    "Joko", "Kartika", "Lestari", "Maya", "Nadia", "Omar", "Putri", "Rizky",
    "Sari", "Tegar", "Umar", "Vina", "Wahyu", "Yoga", "Zahra", "Alya", "Bagas",
    "Dimas", "Farhan", "Intan", "Nabila",
)
NAMA_BELAKANG = (
    "Pratama", "Saputra", "Wijaya", "Lestari", "Hidayat", "Nugroho", "Kusuma",
    "Santoso", "Permata", "Ramadhan", "Setiawan", "Maharani", "Firmansyah",
    "Anggraini", "Utama", "Wibowo", "Syahputra", "Purnama", "Handayani", "Putra",
)


def apply_schema(db, primary=True):
    """Terapkan schema.sql. primary=False membuang PRAGMA journal_mode=WAL
    (snapshot immutable tidak boleh memakai WAL)."""
    script = SCHEMA_PATH.read_text(encoding="utf-8")
    if not primary:
        script = "\n".join(
            line for line in script.splitlines()
            if "journal_mode" not in line.lower()
        )
    db.executescript(script)


def seed_courses(db):
    """Isi katalog lima mata kuliah (idempoten). Pemanggil mengelola transaksi."""
    db.executemany(
        "INSERT OR IGNORE INTO courses (id, kode_mk, nama_mk, sks) VALUES (?,?,?,?)",
        [(i, m.kode, m.nama, m.sks) for i, m in enumerate(MATA_KULIAH, start=1)],
    )


def seed_academic(db, records):
    """Isi students/courses/grades dari list[GradeRecord] dalam SATU transaksi.

    Gagal di tengah jalan -> rollback seluruh batch (tidak ada partial commit).
    """
    students, courses = {}, {}
    for r in records:
        students.setdefault(r.student_id, (r.student_id, r.nim, r.nama, r.program_studi))
        courses.setdefault(r.kode_mk, (r.nama_mk, r.sks))
    course_ids = {kode: i for i, kode in enumerate(sorted(courses), start=1)}
    with db:
        db.executemany(
            "INSERT INTO students (id, nim, nama, program_studi) VALUES (?,?,?,?)",
            sorted(students.values()),
        )
        db.executemany(
            "INSERT INTO courses (id, kode_mk, nama_mk, sks) VALUES (?,?,?,?)",
            [(course_ids[k], k, v[0], v[1]) for k, v in sorted(courses.items())],
        )
        db.executemany(
            "INSERT INTO grades (id, student_id, course_id, nilai) VALUES (?,?,?,?)",
            [(r.no, r.student_id, course_ids[r.kode_mk], r.nilai) for r in records],
        )
