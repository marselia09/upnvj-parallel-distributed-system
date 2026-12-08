# Integration Contract — DPSDPS

**Versi kontrak:** 1.0. Perubahan breaking harus disetujui seluruh pemilik modul sebelum merge.

### Revisi kontrak dataset (acuan utama)

- Dataset utama sintetis: **500 mahasiswa unik, 5 mata kuliah simulasi unik,
  2.500 record nilai**, setiap mahasiswa memiliki kelima mata kuliah tepat sekali.
- Konteks/referensi bersumber dari data publik UPNVJ; nama/NIM/nilai merupakan
  data sintetis. Gina mencatat URL referensi aktual dan tanggal akses dalam laporan.
- Program studi menjadi key pengelompokan statistik; katalog program studi dan
  lima mata kuliah ditetapkan Gina dan dicatat agar dapat direproduksi.
- SQLite; distributed memiliki tepat 3 worker node; mode sequential,
  multiprocessing, distributed.
- Benchmark opsional: 1.000/2.000/10.000/20.000 mahasiswa, masing-masing 5 mata
  kuliah, menghasilkan 5.000/10.000/50.000/100.000 nilai. Labeli sebagai skalabilitas.
- `generate_dataset(record_count, seed)` tetap kompatibel: skenario utama memakai
  `record_count=2500`, membangun 500 mahasiswa × katalog 5 mata kuliah. Seed sama
  menghasilkan konten akademik sama. Input generik untuk unit test boleh lebih kecil;
  validasi skenario utama dilakukan oleh data service sebelum publish/demo utama.
- `validate_records` tetap validator record generik (fixture kecil tetap sah).
  Data service wajib memeriksa jumlah student_id/NIM unik=500, kode_mk unik=5,
  total=2500, lima kode berbeda per mahasiswa dan konsistensi identitas/referensi.
  Dataset tidak lengkap ditolak sebagai dataset utama, tanpa partial commit.
- Hasil utama wajib record_count=2500 dan 500 StudentResult; course_stats punya
  lima key dan statistik program studi mencakup semua record. Replica count/hash
  harus cocok snapshot utama, bukan dihitung ulang dari primary yang berubah.

Ownership dan alur handoff mengikuti PLAN.md: Seli application/persistence,
Gina data/snapshot, Rakha parallel, Nisrina transport/replication, Manda UI/docs.

## 1. Ownership dan dependency
| Provider | Consumer | Interface |
|---|---|---|
| Data Management | Coordinator | generate, validate, CRUD, publish snapshot |
| Repository | Services | read snapshot, persist results, metadata |
| Shared Core | Sequential, pool, worker | process_partition, reduce_results |
| Parallel Service | Coordinator | run_benchmark |
| Coordinator | Dashboard/CLI | TCP request/response |
| Coordinator | Worker | task, replication, heartbeat |
| Worker | Worker | peer status/version |

Tidak ada import dashboard dari core; worker tidak mengakses primary melalui filesystem bersama. Semua penulisan primary melalui antrean writer coordinator. Job membaca snapshot immutable.

## 2. Database schema
```sql
PRAGMA foreign_keys = ON;
CREATE TABLE students (
 id INTEGER PRIMARY KEY, nim TEXT NOT NULL UNIQUE,
 nama TEXT NOT NULL CHECK(length(trim(nama)) > 0),
 program_studi TEXT NOT NULL CHECK(length(trim(program_studi)) > 0)
);
CREATE TABLE courses (
 id INTEGER PRIMARY KEY, kode_mk TEXT NOT NULL UNIQUE,
 nama_mk TEXT NOT NULL CHECK(length(trim(nama_mk)) > 0),
 sks INTEGER NOT NULL CHECK(sks BETWEEN 1 AND 6)
);
CREATE TABLE grades (
 id INTEGER PRIMARY KEY,
 student_id INTEGER NOT NULL REFERENCES students(id),
 course_id INTEGER NOT NULL REFERENCES courses(id),
 nilai REAL NOT NULL CHECK(nilai BETWEEN 0 AND 100),
 UNIQUE(student_id, course_id)
);
CREATE VIEW academic_records AS
 SELECT g.id AS no, s.nama, s.nim, s.program_studi,
 c.kode_mk, c.nama_mk, c.sks, g.nilai
 FROM grades g JOIN students s ON s.id=g.student_id
 JOIN courses c ON c.id=g.course_id;
```
Aplikasi memvalidasi tipe secara strict, nilai finite, NIM/kode tidak kosong, trim string, dan referensi. No adalah ID record nilai, bukan nomor mahasiswa. Generator menggunakan seed tetap dan jumlah record tepat; katalog mahasiswa/mata kuliah harus cukup untuk menghindari pasangan duplikat.

### Metadata primary (kontrak kolom minimum)
| Tabel | Kolom |
|---|---|
| dataset_versions | version PK, seed, record_count, sha256, snapshot_path, created_at |
| jobs | job_id PK, version FK, mode, rules_hash, status, created_at, finished_at, error |
| tasks | task_id PK, job_id FK, partition_id, node_id, attempt, status, error; UNIQUE(job_id, partition_id) |
| processing_results | job_id FK, student_id, result_json; PK(job_id, student_id) |
| job_statistics | job_id PK/FK, statistics_json |
| benchmark_results | benchmark_id PK, job_id FK, worker_count, repeat_no, elapsed_s, record_count, read_s, write_s |
| nodes | node_id PK, host, port, last_seen, status, available_versions_json |
| replication_logs | id PK, node_id FK, version FK, status, checksum, created_at, error |

Status job: QUEUED → RUNNING → SUCCEEDED / FAILED / CANCELLED. Task: PENDING → RUNNING → SUCCEEDED / FAILED; retry mengembalikan ke PENDING dan menaikkan attempt. Timestamp UTC ISO 8601. Status job dan hasil final dipublikasikan dalam satu transaksi. Snapshot hanya memuat tabel akademik dan manifest version; metadata operasional tidak direplikasi.

## 3. Data transfer objects
```python
from dataclasses import dataclass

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
class StudentResult:
    student_id: int
    nim: str
    total_sks: int
    total_courses: int
    average_score: float
    gpa: float
    passed_courses: int
```
PartitionResult memuat student_results, processed_records, grade_histogram (A–E), course_stats dan program_stats (masing-masing key → sum/count). FinalResult memuat seluruh student_results terurut NIM, statistik gabungan, ranking dan record_count. Tidak ada NaN/Infinity dalam JSON.

## 4. Grading rules (usulan, perlu persetujuan)
| Nilai | Huruf | Bobot |
|---|---|---|
| 85–100 | A | 4 |
| 75–<85 | B | 3 |
| 65–<75 | C | 2 |
| 50–<65 | D | 1 |
| 0–<50 | E | 0 |

Lulus mata kuliah jika nilai ≥65. IPK = sum(bobot × SKS)/sum(SKS). Rata-rata nilai = sum(nilai)/jumlah mata kuliah. Ranking IPK descending, NIM ascending. Jangan membulatkan sebelum agregasi; tampilan dua desimal. Aturan disimpan di grading_rules.json dan hash SHA-256 dari JSON canonical disertakan pada job/task. Tidak menentukan kelulusan studi resmi.

## 5. Function interfaces
Signature berikut adalah kontrak implementasi, bukan kode yang sudah berjalan.
```python
def generate_dataset(record_count: int, seed: int) -> list[GradeRecord]: ...
def validate_records(records: list[GradeRecord]) -> ValidationReport: ...
def publish_snapshot(seed: int | None) -> DatasetManifest: ...
def load_records(version: int, student_ids: list[int] | None = None) -> list[GradeRecord]: ...
def partition_students(records: list[GradeRecord], parts: int) -> list[list[GradeRecord]]: ...
def process_partition(records: list[GradeRecord], rules: GradingRules) -> PartitionResult: ...
def reduce_results(parts: list[PartitionResult]) -> FinalResult: ...
def run_sequential(records: list[GradeRecord], rules: GradingRules) -> FinalResult: ...
def run_parallel(records: list[GradeRecord], rules: GradingRules, workers: int) -> FinalResult: ...
def run_benchmark(version: int, workers: list[int], repeats: int = 5) -> BenchmarkReport: ...
def submit_job(version: int, mode: str, options: dict) -> str: ...
def get_job(job_id: str) -> JobStatus: ...
def sync_node(node_id: str, version: int) -> SyncReport: ...
```
ValidationReport: valid, accepted_count, errors[{row,field,code,message}]. DatasetManifest: version, record_count, byte_size, sha256, seed. BenchmarkReport: raw_runs, medians, speedup, throughput, efficiency, environment. JobStatus: job_id, status, progress, version, error, result_available. SyncReport: node_id, version, status, checksum. Definisikan tipe ini di core/models.py. Fungsi processing murni, tanpa I/O atau side effect; top-level picklable untuk spawn. Gunakan main guard pada entrypoint proses.

## 6. TCP protocol
Setiap frame: 4 byte unsigned big-endian panjang payload, diikuti JSON UTF-8. Maksimum frame 8 MiB; snapshot dan hasil besar dikirim per chunk. Gunakan sendall dan recv_exact; EOF prematur, panjang nol atau melebihi batas ditolak. Timeout koneksi 5 detik, timeout task configurable 60 detik. Satu request/response per koneksi, kecuali transfer chunk menggunakan rangkaian request independen dengan transfer_id.

```json
{
  "protocol_version": 1,
  "request_id": "req-001",
  "type": "PROCESS_TASK",
  "sender": "coordinator",
  "payload": {
    "job_id": "job-001", "task_id": "task-001", "attempt": 1,
    "dataset_version": 2, "rules_hash": "<sha256>",
    "student_ids": [1, 2, 3]
  }
}
```
Response: protocol_version, request_id (echo), type, sender, payload; error payload berisi code, message, retryable. UUID untuk ID produksi. Task diterima dengan ACK cepat, hasil dikirim kemudian ke coordinator. Worker menolak task bila versi/rules tidak cocok.

| Type | Arah | Payload minimum / respons |
|---|---|---|
| GENERATE_DATA | Client→C | record_count, seed / job_id |
| VALIDATE_DATA | Client→C | version / validation report |
| DATA_QUERY | Client→C | version, offset, limit, filters / rows |
| DATA_MUTATION | Client→C | operation, entity, data / new version |
| SUBMIT_JOB | Client→C | version, mode, options / job_id |
| GET_JOB | Client→C | job_id / status |
| GET_RESULTS | Client→C | job_id, offset, limit / rows, statistics |
| GET_STATUS | Client→C | none / nodes, replica versions |
| SYNC_REQUEST | Client→C | version, node_ids / job_id |
| REGISTER_NODE | W→C | node_id, host, port, versions / ACK |
| HEARTBEAT | W→C | node_id, active_tasks, versions / ACK |
| PROCESS_TASK | C→W | job_id, task_id, attempt, version, rules_hash, student_ids / ACK |
| TASK_RESULT | W→C | task_id, attempt, result or transfer_id / ACK |
| TASK_ERROR | W→C | task_id, attempt, error / ACK |
| PEER_STATUS | W→W | node_id / status, versions, checksum |
| TRANSFER_BEGIN | C↔W | transfer_id, kind, version/task_id, byte_size, sha256 / ACK |
| TRANSFER_CHUNK | C↔W | transfer_id, offset, base64 data / next_offset |
| TRANSFER_END | C↔W | transfer_id / verification ACK |

Mode: sequential, multiprocessing, benchmark, distributed. C = coordinator; W = worker. Batasi pagination dan partisi agar frame tidak melampaui limit. Chunk raw maksimum 256 KiB. Hasil besar diserialisasi ke JSON UTF-8 dan ditransfer dengan kind=result; snapshot menggunakan kind=snapshot. TASK_RESULT dengan transfer_id baru diterima setelah transfer lengkap.

### Endpoint integrasi live yang sudah tersedia

- SUBMIT_JOB: mode sequential/multiprocessing/distributed; options `{}` untuk
  sequential/distributed dan `{"workers":2}` untuk multiprocessing (integer 1–64).
  Options disimpan pada `job_options`; GET_JOB processing mengembalikan mode/options/tasks.
- RUN_BENCHMARK: version, workers (1–8 ukuran pool unik 1–64), repeats (1–20,
  default 5), include_distributed (bool, default false) → job_id cepat.
  GET_JOB operation menyediakan result report setelah SUCCEEDED.
- GET_JOBS: offset/limit → rows/total gabungan processing dan operation jobs.
- GET_STATUS juga menyediakan rules, rules_hash dan modes sehingga dashboard
  menggunakan aturan grading backend, bukan konversi terpisah.
- DATA_MUTATION update_grade dapat menyertakan version untuk menolak edit dari
  snapshot lama; update valid mempublish versi baru, bukan mengubah snapshot lama.
- Operation jobs generate/sync/mutation/benchmark disimpan pada service_jobs;
  startup menandai operasi terinterupsi FAILED. Benchmark raw masuk benchmark_results
  dan artefak CSV/JSON disimpan pada storage/benchmarks/<experiment_id>.
- Local pool timing meliputi partition/startup/compute/merge. Snapshot read/export
  dicatat terpisah. Distributed report mengukur coordinator submit→persist termasuk
  TCP worker, tidak termasuk polling client. Dua batas ukur tidak dicampur.

## 7. Replication contract
1. Commit data akademik, buat snapshot konsisten dan publish manifest sebelum menerima job versi tersebut.
2. TRANSFER_BEGIN mencatat ukuran, hash dan versi; tulis chunk berurutan ke file sementara dengan offset tervalidasi.
3. TRANSFER_END memverifikasi byte count, SHA-256, integrity_check, manifest version dan record count.
4. Atomic rename ke nama versioned; ACK hanya setelah berhasil. Snapshot lama dipertahankan untuk job aktif.
5. Coordinator mencatat status SYNCED/OUTDATED/FAILED/OFFLINE. Node offline melakukan sync saat reconnect. Tidak ada penulisan akademik dari worker.
6. Untuk membandingkan replica, gunakan hash file snapshot immutable yang sama; jangan membandingkan hash primary yang terus berubah.

## 8. Error handling dan concurrency
| Code | Tindakan |
|---|---|
| INVALID_DATA / INVALID_MESSAGE | Tolak, jangan retry otomatis |
| VERSION_MISMATCH / RULES_MISMATCH | Sinkronisasi atau tolak task |
| CHECKSUM_MISMATCH | Hapus file sementara, ulang transfer |
| NODE_OFFLINE / TIMEOUT | Retry terbatas, reassign |
| DB_BUSY | Retry writer terbatas dengan backoff |
| DUPLICATE_TASK | ACK idempotent, jangan simpan dua kali |
| INTERNAL_ERROR | Log detail lokal, respons aman |

Coordinator memeriksa attempt dan task ID sebelum menerima hasil. Maksimum dua retry setelah attempt pertama. Heartbeat setiap 2 detik; offline setelah 6 detik. Restart coordinator menandai job RUNNING sebagai FAILED/interrupted untuk dijalankan ulang; tidak ada failover otomatis. Writer tunggal, queue bounded, transaksi atomik; koneksi SQLite tidak dibagikan antar-process.

## 9. Standar integrasi
- Python 3.12, dependency versions dipin setelah smoke test lintas OS.
- Config host/port, storage path, timeout, rules dan seed terpusat; jangan hardcode path pengguna.
- Git feature branches, PR review pemilik core, pytest sebelum merge; storage runtime di .gitignore.
- Log berisi UTC, level, node_id, job_id, task_id; tidak mencatat seluruh dataset.
- Socket localhost default; LAN hanya jaringan tepercaya. TLS/authentication produksi di luar scope.
- Dashboard polling status dan menggunakan job ID; cegah submit ulang akibat Streamlit rerun.

Lihat [ARCHITECTURE.md](ARCHITECTURE.md) untuk desain dan [PLAN.md](PLAN.md) untuk acceptance tests.
