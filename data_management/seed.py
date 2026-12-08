"""Katalog akademik reproducible dan pengisian database (kontrak v1).

Seluruh nama, NIM, dan nilai adalah SINTETIS. Daftar program studi mengacu pada
informasi publik UPNVJ (lihat komentar PROGRAM_STUDI); catat URL dan tanggal
akses di laporan.
"""
import sqlite3
from pathlib import Path
from typing import NamedTuple

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


class ProgramStudi(NamedTuple):
    kode: int    # 2 digit pada NIM sintetis
    nama: str
    bobot: int   # proporsi mahasiswa; 50:200:150:100 -> 500 mahasiswa = 50/200/150/100


class MataKuliah(NamedTuple):
    kode: str
    nama: str
    sks: int


# Sumber: menu "Program Studi" situs resmi FIK UPNVJ (new-fik.upnvj.ac.id) memuat
# D-3 Sistem Informasi, S-1 Informatika, S-1 Sistem Informasi, S-1 Sistem Informasi
# (RPL), S-1 Data Sains, dan S-2 Sistem Informasi. Dataset simulasi memakai empat
# program reguler D-3/S-1; jalur RPL dan jenjang S-2 tidak dimasukkan. Bobot
# proporsi hanyalah asumsi simulasi (bukan jumlah mahasiswa sebenarnya).
PROGRAM_STUDI = (
    ProgramStudi(1, "D-3 Sistem Informasi", 50),
    ProgramStudi(2, "S-1 Informatika", 200),
    ProgramStudi(3, "S-1 Sistem Informasi", 150),
    ProgramStudi(4, "S-1 Data Sains", 100),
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
    """Terapkan schema.sql lewat executescript (untuk database baru/snapshot).

    primary=False membuang PRAGMA journal_mode=WAL: snapshot immutable tidak
    boleh memakai WAL. Jangan dipanggil di dalam callback SingleWriter
    (executescript melakukan COMMIT); di sana pakai schema_statements().
    """
    lines = SCHEMA_PATH.read_text(encoding="utf-8").splitlines()
    if not primary:
        lines = [l for l in lines if not l.lstrip().upper().startswith("PRAGMA JOURNAL_MODE")]
    db.executescript("\n".join(lines))


def schema_statements():
    """Pernyataan DDL schema.sql (tanpa PRAGMA) untuk dijalankan satu per satu
    lewat db.execute, misalnya di dalam callback SingleWriter."""
    lines = [
        l for l in SCHEMA_PATH.read_text(encoding="utf-8").splitlines()
        if not l.lstrip().upper().startswith("PRAGMA")
    ]
    statements, buffer = [], ""
    for line in lines:
        buffer += line + "\n"
        if sqlite3.complete_statement(buffer):
            statements.append(buffer.strip())
            buffer = ""
    return statements


def seed_courses(db):
    """Isi katalog lima mata kuliah (idempoten). Pemanggil mengelola transaksi."""
    db.executemany(
        "INSERT OR IGNORE INTO courses (id, kode_mk, nama_mk, sks) VALUES (?,?,?,?)",
        [(i, m.kode, m.nama, m.sks) for i, m in enumerate(MATA_KULIAH, start=1)],
    )


def insert_academic(db, records):
    """Sisipkan list[GradeRecord] ke students/courses/grades.

    TIDAK mengatur transaksi (aman dipanggil di dalam callback SingleWriter yang
    tidak boleh commit). Mahasiswa/mata kuliah yang sudah ada dipakai ulang bila
    identitasnya sama, selain itu ValueError. Pelanggaran constraint SQL
    (NIM ganda, pasangan ganda, FK) memunculkan sqlite3.IntegrityError.
    """
    students = {
        row[0]: (row[1], row[2], row[3])
        for row in db.execute("SELECT id, nim, nama, program_studi FROM students")
    }
    courses = {
        row[1]: (row[0], row[2], row[3])
        for row in db.execute("SELECT id, kode_mk, nama_mk, sks FROM courses")
    }
    new_students, new_courses = {}, {}
    for r in records:
        identity = (r.nim, r.nama, r.program_studi)
        known = students.get(r.student_id, new_students.get(r.student_id))
        if known is not None and known != identity:
            raise ValueError(f"Identitas mahasiswa {r.student_id} bertentangan dengan data yang ada")
        if known is None:
            new_students[r.student_id] = identity
        info = (r.nama_mk, r.sks)
        if r.kode_mk in courses:
            if courses[r.kode_mk][1:] != info:
                raise ValueError(f"Mata kuliah {r.kode_mk} bertentangan dengan data yang ada")
        else:
            if new_courses.get(r.kode_mk, info) != info:
                raise ValueError(f"Mata kuliah {r.kode_mk} tidak konsisten dalam batch")
            new_courses[r.kode_mk] = info

    course_ids = {kode: v[0] for kode, v in courses.items()}
    next_id = max(course_ids.values(), default=0)
    for kode in sorted(new_courses):
        next_id += 1
        course_ids[kode] = next_id

    db.executemany(
        "INSERT INTO students (id, nim, nama, program_studi) VALUES (?,?,?,?)",
        [(sid,) + ident for sid, ident in sorted(new_students.items())],
    )
    db.executemany(
        "INSERT INTO courses (id, kode_mk, nama_mk, sks) VALUES (?,?,?,?)",
        [(course_ids[k],) + (k,) + new_courses[k] for k in sorted(new_courses)],
    )
    db.executemany(
        "INSERT INTO grades (id, student_id, course_id, nilai) VALUES (?,?,?,?)",
        [(r.no, r.student_id, course_ids[r.kode_mk], r.nilai) for r in records],
    )


def seed_academic(db, records):
    """insert_academic dalam SATU transaksi (untuk koneksi biasa, bukan writer).
    Gagal di tengah jalan -> rollback seluruh batch."""
    with db:
        insert_academic(db, records)
