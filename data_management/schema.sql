-- Skema akademik (kontrak v1, docs/INTEGRATION.md bagian 2).
-- Tabel metadata operasional (dataset_versions, jobs, dst.) ada di core/database.py.
-- Catatan: PRAGMA foreign_keys berlaku per koneksi; core.database.connect() juga
-- menyetelnya. journal_mode=WAL hanya untuk primary, bukan untuk snapshot
-- immutable (lihat apply_schema(..., primary=False) di seed.py).
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA busy_timeout = 5000;

CREATE TABLE IF NOT EXISTS students (
    id            INTEGER PRIMARY KEY,
    nim           TEXT NOT NULL UNIQUE,
    nama          TEXT NOT NULL CHECK (length(trim(nama)) > 0),
    program_studi TEXT NOT NULL CHECK (length(trim(program_studi)) > 0)
);

CREATE TABLE IF NOT EXISTS courses (
    id      INTEGER PRIMARY KEY,
    kode_mk TEXT NOT NULL UNIQUE,
    nama_mk TEXT NOT NULL CHECK (length(trim(nama_mk)) > 0),
    sks     INTEGER NOT NULL CHECK (sks BETWEEN 1 AND 6)
);

CREATE TABLE IF NOT EXISTS grades (
    id         INTEGER PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES students(id),
    course_id  INTEGER NOT NULL REFERENCES courses(id),
    nilai      REAL NOT NULL CHECK (nilai BETWEEN 0 AND 100),
    UNIQUE (student_id, course_id)
);

CREATE INDEX IF NOT EXISTS idx_grades_student ON grades(student_id);

CREATE VIEW IF NOT EXISTS academic_records AS
    SELECT g.id AS no, g.student_id, s.nama, s.nim, s.program_studi,
           c.kode_mk, c.nama_mk, c.sks, g.nilai
    FROM grades g
    JOIN students s ON s.id = g.student_id
    JOIN courses  c ON c.id = g.course_id;
