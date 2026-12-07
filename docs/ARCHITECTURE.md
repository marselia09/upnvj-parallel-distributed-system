# System Architecture — DPSDPS

**Versi:** 1.0 — rancangan untuk persetujuan tim

Revisi kapasitas: dataset utama sintetis dengan referensi konteks publik UPNVJ,
500 mahasiswa, 5 mata kuliah simulasi dan 2.500 nilai (lima per mahasiswa),
dikelompokkan menurut program studi, disimpan di SQLite dan diproses oleh tiga
worker node. Mode: sequential, multiprocessing, distributed. Skala
5.000/10.000/50.000/100.000 nilai hanya eksperimen opsional, bukan pengganti utama.

Ownership: Seli coordinator application/integrasi/core/config; Gina dataset,
database/repository/snapshot; Rakha parallel/benchmark; Nisrina TCP coordinator,
worker/scheduler/replication; Manda dashboard/dokumentasi. Pembagian penulisan
BAB/subbab mengikuti [PLAN.md](PLAN.md#pembagian-pengembangan-dan-penulisan-laporan).

## 1. Prinsip desain
Modular layered architecture dalam satu monorepo. Coordinator–Worker untuk distribusi; Primary–Replica untuk data akademik; shared processing engine untuk memastikan algoritma identik. Dashboard adalah client, bukan tempat implementasi algoritma. Primary memiliki satu writer melalui coordinator/application service; proses lain tidak menulis langsung.

## 2. High-level architecture
```mermaid
flowchart TD
    UI[Streamlit Dashboard] -->|TCP JSON| C[Coordinator / Application Service]
    CLI[CLI Client] --> C
    C --> D[Data Management Service]
    C --> P[Parallel Service]
    C --> S[Distributed Scheduler]
    D --> R[Repository / Single Writer]
    P --> R
    S --> R
    R --> DB[(Primary SQLite)]
    D --> V[Validator / Generator]
    P --> SE[Sequential Engine]
    P --> MP[Multiprocessing Pool]
    SE --> G[Shared Grade Processor]
    MP --> G
    DB --> B[Snapshot Manager]
    S <-->|TCP| N1[Worker 1]
    S <-->|TCP| N2[Worker 2]
    S <-->|TCP| N3[Worker 3]
    B --> N1
    B --> N2
    B --> N3
    N1 --> R1[(Replica 1)]
    N2 --> R2[(Replica 2)]
    N3 --> R3[(Replica 3)]
    N1 <-.-> N2
    N2 <-.-> N3
    N3 <-.-> N1
```
Worker mengimpor paket grade processor yang sama; panah ke replica menunjukkan akses lokal read-only. Dashboard mengakses semua operasi melalui client TCP agar aturan single writer konsisten. Ini merupakan penyempurnaan dari rancangan awal yang mengizinkan pemanggilan service langsung dari dashboard.

## 3. Stack dan deployment
| Komponen | Teknologi |
|---|---|
| Runtime | Python 3.12, virtualenv |
| Data | sqlite3, Faker, random.Random |
| Validasi | Pydantic 2, constraint SQL |
| Processing | Python, concurrent.futures.ProcessPoolExecutor dengan spawn |
| Network | socket TCP, JSON UTF-8 length-prefixed |
| Dashboard | Streamlit, Pandas, Plotly |
| Testing | pytest |
| Version control | Git/GitHub |

| Proses | Host default | Port | Storage |
|---|---|---|---|
| Dashboard | 127.0.0.1 | 8501 | Tidak menyimpan database |
| Coordinator | 127.0.0.1 | 5000 | primary.db, snapshots/ |
| Worker 1 | 127.0.0.1 | 5001 | node_1/ |
| Worker 2 | 127.0.0.1 | 5002 | node_2/ |
| Worker 3 | 127.0.0.1 | 5003 | node_3/ |

Coordinator melayani client dan registrasi worker; setiap worker membuka listener untuk task, sync dan peer check. Pada LAN gunakan IP aktual melalui konfigurasi, firewall terbatas dan jaringan tepercaya. Tidak mengekspos socket ke internet.

## 4. Data architecture
```mermaid
erDiagram
    STUDENTS ||--o{ GRADES : memiliki
    COURSES ||--o{ GRADES : dinilai
    DATASET_VERSIONS ||--o{ JOBS : digunakan
    JOBS ||--o{ TASKS : dibagi
    JOBS ||--o{ PROCESSING_RESULTS : menghasilkan
    JOBS ||--o{ BENCHMARK_RESULTS : mengukur
    NODES ||--o{ REPLICATION_LOGS : menerima
    DATASET_VERSIONS ||--o{ REPLICATION_LOGS : direplikasi
```
Data akademik dinormalisasi menjadi students, courses, grades. View academic_records menyajikan delapan atribut awal. Primary menggunakan foreign_keys=ON pada setiap koneksi, WAL, busy_timeout dan transaksi singkat. Metadata job tidak ikut snapshot akademik. Dataset version menunjuk snapshot immutable yang berisi tiga tabel akademik dan manifest versi.

## 5. Processing architecture
```mermaid
flowchart LR
    A[Immutable snapshot] --> B[Partition by student_id]
    B --> C[Sequential]
    B --> D[Process pool]
    B --> E[Three remote workers]
    C --> F[Shared reducer]
    D --> F
    E --> F
    F --> G[Validate and persist]
```
Semua nilai seorang mahasiswa harus berada dalam satu partisi. Partisi deterministik berdasarkan daftar student_id terurut, dibagi menurut perkiraan jumlah record. Worker mengembalikan ringkasan per mahasiswa dan statistik parsial berupa sum/count/histogram; reducer menggabungkan sum/count, bukan rata-rata dari rata-rata. Ranking global dihitung setelah agregasi dengan tie-break NIM. Aturan konversi dan schema mengikuti INTEGRATION.md.

Benchmark membandingkan sequential dan multiprocessing dengan snapshot, fungsi, output dan batas pengukuran yang sama. Waktu utama meliputi partisi, startup pool, serialisasi, komputasi dan merge; pembacaan awal dan penulisan hasil dicatat terpisah. Gunakan perf_counter, lima pengulangan, median dan konfigurasi 2/4/8 worker jika perangkat mendukung. Throughput = record / detik; speedup = median sequential / median parallel; efficiency = speedup / jumlah worker × 100%. Distributed timing dilaporkan terpisah karena overhead jaringan dan replikasi.

Jumlah process pool 2/4/8 berbeda dari jumlah worker node distributed yang tetap 3.
Pada dataset utama 2.500 nilai, overhead dapat membuat multiprocessing lebih lambat;
hasil tersebut valid dan harus dianalisis, bukan diganti oleh hasil dataset besar.

## 6. Distributed execution
```mermaid
sequenceDiagram
    participant U as Client
    participant C as Coordinator
    participant W as Worker
    participant R as Replica
    U->>C: SUBMIT_JOB(version, mode)
    C-->>U: JOB_ACCEPTED(job_id)
    C->>W: PROCESS_TASK(job_id, task_id, version, student_ids)
    W->>R: Read immutable snapshot
    W-->>C: TASK_RESULT(partial results)
    C->>C: Deduplicate, merge, validate, persist
    U->>C: GET_JOB(job_id)
    C-->>U: Status and result reference
```
Coordinator menjalankan job di background dengan antrean terbatas. Worker register, heartbeat setiap 2 detik; offline setelah 6 detik tanpa heartbeat. Task timeout awal 60 detik, maksimum dua retry, dapat dikonfigurasi. Task yang gagal dialihkan ke worker aktif dengan versi sama. Hasil diterima satu kali per task ID; hasil terlambat dari attempt lama diabaikan. Jika tidak ada worker yang memenuhi syarat, job gagal dengan alasan jelas. Peer check langsung antar-worker memeriksa status dan versi; tidak ada pemilihan leader.

## 7. Replication architecture
Coordinator membuat snapshot akademik konsisten melalui SQLite Backup API, lalu menyalin tabel akademik ke database snapshot khusus dalam transaksi. Snapshot diberi versi monotonik dan SHA-256. Worker menerima chunk ke file sementara, memverifikasi panjang, checksum, integrity_check dan versi, lalu atomic rename ke file versi baru. Snapshot lama tetap tersedia selama digunakan job. ACK dikirim setelah file aktif dan tervalidasi. Replica read-only untuk processing. Replikasi asynchronous/eventual consistency; version gate mencegah pemrosesan versi salah. Tidak ada jaminan strong consistency lintas node.

## 8. Dashboard
Overview, Data Management, Grade Processing, Parallel Benchmark, Distributed Jobs, Node Monitoring, Replication, Testing/Documentation. Poll status melalui GET_JOB/GET_STATUS, tampilkan last_seen dan error aktual. Statistik berasal dari hasil yang tersimpan, bukan angka hardcoded. Semua hasil diberi label versi dan mode.

## 9. Struktur repository
```text
student-processing-system/
  config/            # settings.py, nodes.json, grading_rules.json
  core/              # models.py, database.py, repository.py, grade_processor.py, reducer.py
  data_management/   # generator.py, validators.py, data_service.py
  parallel/          # sequential.py, multiprocessing_engine.py, benchmark.py
  distributed/       # coordinator.py, worker.py, client.py, protocol.py, scheduler.py, replication.py, heartbeat.py
  dashboard/         # app.py, pages/, components/
  storage/           # primary.db, snapshots/, replicas/, logs/ (gitignored)
  scripts/           # setup.py, run_cluster.py, run_benchmark.py
  tests/             # unit/, integration/, fixtures/
  docs/              # four design documents, screenshots/, reports/
  requirements.txt
  README.md
  .gitignore
```
## 10. Keputusan dan trade-off (ADR)
| ADR | Keputusan | Konsekuensi |
|---|---|---|
| 01 | Monorepo modular | Mudah integrasi; perlu ownership jelas |
| 02 | SQLite single writer | Setup ringan; write throughput terbatas |
| 03 | Shared processor | Hasil sebanding; perubahan core perlu review |
| 04 | Spawn process pool | Lintas OS; overhead startup |
| 05 | TCP JSON | Transparan untuk pembelajaran; framing wajib |
| 06 | Snapshot replication | Sederhana diverifikasi; transfer full snapshot mahal |
| 07 | Coordinator terpusat | Scheduling sederhana; single point of failure |
| 08 | Localhost default | Aman untuk simulasi; LAN perlu konfigurasi |

Batasan: tidak menjamin speedup, tidak menyediakan failover coordinator otomatis, tidak mengklaim simulasi satu host sebagai cluster fisik. Lihat [INTEGRATION.md](INTEGRATION.md) dan [PLAN.md](PLAN.md).
