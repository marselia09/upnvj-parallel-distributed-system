# Checklist implementasi tim

Kontrak utama: [INTEGRATION.md](docs/INTEGRATION.md). Cara menguji dan arti
hasil: [testing.md](docs/testing.md). Centang hanya setelah bukti test tersedia.

Status working tree setelah implementasi Nisrina: **59 tests lulus** pada
Python 3.14, termasuk protocol, replica transfer, cluster TCP, empat OS process,
timeout/reassignment, dedup/stale attempt dan restart/reconnect. Checklist
implementasi tidak otomatis berarti integrasi UI, laporan lengkap atau seluruh
acceptance scenario sudah selesai. Perubahan lokal belum otomatis ada di GitHub.

## Pilihan implementasi tugas

- **Komputasi paralel: multiprocessing saja**, untuk pengolahan nilai mahasiswa
  menggunakan ProcessPoolExecutor/spawn. Sequential menjadi baseline benchmark.
- Sistem terdistribusi: target minimal dua, yaitu socket client–server dan
  simulasi replication. Implementasi TCP/transfer replica Nisrina sudah tersedia.

## Urutan dan dependency

1. Seli menyediakan core/config (tersedia).
2. Dataset/snapshot Gina dan engine sequential/multiprocessing Rakha sudah tersedia.
3. Nisrina sudah menghubungkan data/snapshot ke coordinator TCP, replica dan scheduler.
4. Berikutnya Rakha/Seli menghubungkan adapter multiprocessing/benchmark;
   Manda mengintegrasikan UI dengan client TCP aktual.
5. Semua pemilik menjalankan gate integrasi sebelum meminta review/merge.

## Prioritas agar aplikasi terpadu dapat dijalankan

Panduan backend manual sudah tersedia di [README — How to run](README.md#how-to-run--backend-sequential-dan-distributed).

- [x] Dokumentasikan prasyarat, setup metadata, coordinator + 3 worker, generate,
  sync, sequential/distributed, hasil yang diharapkan dan troubleshooting.
- [ ] Seli + Rakha: adapter multiprocessing/benchmark ke coordinator dan validasi options.
- [ ] Seli: launcher cluster dan benchmark CLI; scripts saat ini masih placeholder.
- [ ] Manda: dashboard sebagai client backend aktual, rules A–E dan format benchmark.
- [ ] Gina + Seli: perbaiki review R1–R3 sebelum sign-off repository.
- [ ] Semua: fresh setup target Python 3.12, test UI end-to-end, screenshot/video aktual.

Backend sequential/distributed sudah dapat dijalankan melalui terminal TCP.
Dashboard masih demo terpisah. Integrasi anggota lain tetap ditunda sampai diminta.

## Acuan dataset dan laporan

Dataset utama wajib: **500 mahasiswa sintetis × 5 mata kuliah simulasi = 2.500
nilai**, dikelompokkan berdasarkan program studi, SQLite, tiga worker node.
Referensi konteks memakai data publik UPNVJ; catat URL aktual dan tanggal akses.
Data sintetis tidak boleh diklaim sebagai identitas/nilai mahasiswa aktual.
Sequential, multiprocessing dan distributed wajib memakai versi data/aturan sama.

Eksperimen opsional: 1.000/2.000/10.000/20.000 mahasiswa menghasilkan
5.000/10.000/50.000/100.000 nilai, tetap lima mata kuliah per mahasiswa. Skala
tambahan tidak menggantikan dataset utama. Multiprocessing lebih lambat pada
dataset kecil tetap hasil yang sah; analisis overhead startup/serialisasi/merge.

Pembagian laporan lengkap: [PLAN.md](docs/PLAN.md#pembagian-pengembangan-dan-penulisan-laporan).
BAB II ditulis masing-masing sesuai topiknya dan disatukan Seli.

## Seli — foundation dan integrator

- [x] DTO di `core/models.py`, rules/config terpusat.
- [x] Shared processor/reducer dan partition per mahasiswa.
- [x] Single writer, metadata schema, application job lifecycle.
- [x] Setup CLI, fixture integration dan recovery restart tests.
- [x] Review teknis schema/repository Gina; hasil dan reproduksi tersedia di
  [SCHEMA_REPOSITORY_REVIEW.md](docs/SCHEMA_REPOSITORY_REVIEW.md).
- [ ] Tuntaskan tindak lanjut R1–R3 bersama Gina sebelum sign-off integrasi
  concurrency/restart; review selesai tidak berarti seluruh temuan sudah diperbaiki.
- [x] Adapter distributed terhubung oleh Nisrina melalui application existing;
  shared processor/reducer digunakan tanpa duplikasi algoritma.
- [ ] Integrasikan adapter multiprocessing dan benchmark bersama Rakha.
- [ ] Lengkapi launcher cluster dan benchmark CLI setelah modul provider tersedia.
- [x] Uji startup coordinator/worker, bounded queue BUSY, error protocol dan
  restart/reconnect untuk alur distributed.
- [ ] Lengkapi pengujian concurrency lintas generate/mutation/benchmark/UI dan
  error propagation untuk seluruh service setelah adapter lain tersedia.
- [ ] Jalankan seluruh gate TC01–TC20 bersama pemilik modul.
- [ ] Tulis BAB I, BAB III kebutuhan/arsitektur/integrasi, 4.1, 5.2 dan BAB VI;
  satukan BAB II, hasil validasi Gina serta pengujian akhir semua anggota.

Gate awal: `python -m unittest tests.test_integration tests.test_processing -v`.
Selesai integrasi jika hasil final atomik, snapshot version tetap, dan engine gagal
tidak meninggalkan hasil parsial. Benchmark memakai endpoint terpisah dari engine
FinalResult; sepakati adapter sebelum menambah mode tersebut.

## Gina — data, schema, repository

- [x] Isi `data_management/schema.sql` sesuai schema kontrak; aktifkan FK/WAL/busy_timeout.
- [x] `generator.generate_dataset(record_count, seed) -> list[GradeRecord]`.
  Seed sama menghasilkan isi sama; jumlah tepat; pasangan mahasiswa/matkul unik.
  Pada input 2500: tepat 500 mahasiswa, 5 mata kuliah, lima nilai per mahasiswa.
- [x] Implementasikan repository `load_records(version, student_ids=None)` dari snapshot di DataService.
- [x] Operasi data melalui single writer: insert/replace, update nilai, delete nilai/mahasiswa;
  validator sebelum transaksi dan rollback seluruh batch.
- [x] `seed.py`: katalog lima mata kuliah dan program studi reproducible; dataset
  utama 500 mahasiswa/2.500 nilai, skala tambahan hanya opsional.
- [x] `publish_snapshot(seed) -> DatasetManifest`: academic-only snapshot immutable,
  manifest versi, checksum, byte_size/count; register versi setelah publish sukses.
- [x] Tambahkan tests SQL duplicate NIM/pair, invalid FK, SKS dan score (TC02–03).
- [x] Tambahkan test snapshot: primary diperbarui tetapi snapshot lama tetap sama (TC19).
- [x] Validasi kelengkapan dataset utama di data service sebelum publish; jangan
  membatasi validator core generik sehingga fixture kecil menjadi invalid.
- [ ] Tulis 3.3, 3.10, 4.2 dan hasil pengujian validasi data untuk diintegrasikan ke 5.2.
- [x] Integrasikan instance DataService, snapshot publisher dan load_records dengan
  coordinator aktual; uji alur generate → publish → submit job dari client.
- [ ] R1 (tinggi): validasi strict ID pada update/delete; test boolean/string/float
  ditolak tanpa perubahan data.
- [ ] R2 (tinggi): recovery snapshot orphan pada crash rename→register; test
  restart→publish berhasil dan versi lama tetap utuh.
- [ ] R3 (sedang): koordinasi publisher lintas instance/reservasi versi dan temp
  ownership; test publish concurrent tidak saling menghapus/menimpa snapshot.

Gate otomatis awal: `python -m unittest tests.test_data -v`.
Gate lanjutan/manual terperinci: `docs/testing.md` baris TC02–03/10/19.
Jangan memakai primary live untuk pemrosesan job.

## Rakha — parallel dan benchmark

- [x] `parallel/sequential.py`: `run_sequential(records, rules) -> FinalResult`.
- [x] `parallel/multiprocessing_engine.py`:
  `run_parallel(records, rules, workers) -> FinalResult` memakai spawn,
  `partition_students`, shared processor dan reducer.
- [x] Tangani empty input, validasi workers positif, dan propagasi exception via Future.result.
- [ ] Tambahkan regression test exception worker dan kesetaraan dataset utama penuh.
- [ ] `parallel_service.py`: load versi immutable dan adapter engine coordinator.
- [x] `benchmark.py`: generated/records benchmark, 5 repeat sequential/pool 2/4/8
  dan ekspor raw CSV; hasil 2.500 nilai tersedia di `benchmark_results/raw_benchmark.csv`.
- [x] `metrics.py`: median, throughput, speedup, efficiency (%), environment.
- [ ] Ganti read_s/write_s placeholder 0.0 dengan pengukuran I/O pada service jika
  operasi baca/tulis ikut benchmark; jika compute-only, labeli secara eksplisit.
- [ ] Simpan environment, seed, rules_hash, snapshot version dan variasi waktu
  bersama raw hasil; selaraskan urutan run bergantian sesuai prosedur PLAN.
- [ ] Ukur partition/startup/serialisasi/merge secara setara; jangan mengarang speedup.
- [x] Tambahkan tests metrik dasar dan zero duration di `tests/test_metrics.py`.
- [ ] Tambahkan test agregasi BenchmarkReport, jumlah raw run dan ekspor CSV.
- [ ] Tulis 4.3 dan 5.3 berdasarkan raw benchmark aktual; jelaskan overhead.

Gate otomatis: `python -m unittest tests.test_parallel tests.test_metrics -v`.
Gate TC06: simpan CSV raw aktual 2.500 nilai wajib dan analisis overhead;
5.000/10.000/50.000/100.000 nilai opsional untuk skalabilitas.

## Nisrina — TCP, scheduler, worker, replication

- [x] `protocol.py`: `recv_exact(sock, size) -> bytes`, `send_message(sock, message)`,
  `receive_message(sock) -> dict`. Framing 4-byte unsigned big-endian; JSON UTF-8.
- [x] Tolak EOF prematur, frame nol/>8 MiB, UTF-8/JSON invalid dengan `ValueError`
  atau subclass; koneksi socket memakai timeout config.
- [x] `client.py`: UUID request ID, echo validation, error mapping, pagination.
- [x] `coordinator.py`: satu application instance; background queue bounded;
  SUBMIT_JOB mengembalikan ID cepat dan GET_JOB hanya polling.
- [x] Worker register, heartbeat, PEER_STATUS langsung dan replica read-only.
- [x] Scheduler student-level; task/version/rules gate; dedup task ID + attempt;
  dua retry maksimal dan reassign; tidak ada worker → gagal jelas.
- [x] Replication: chunk <=256 KiB, offset berurutan, hash/size/integrity/manifest/count
  verification, atomic publish, ACK setelah valid, versi lama dipertahankan.
- [x] Integrasikan `distributed_service.py` sebagai adapter FinalResult.
- [x] Implementasikan executable module coordinator/worker dengan main guard.
- [x] Tambahkan tests real coordinator+3 workers dan skenario failure pada matrix;
  cakupan/batasan aktual dijelaskan pada laporan, termasuk uji empat OS process.
- [x] Tulis 4.4 dan 5.4: [DISTRIBUTED_REPORT.md](docs/DISTRIBUTED_REPORT.md).

Implementasi Nisrina tersedia sebagai perubahan lokal; setup/launcher, dashboard,
benchmark service dan perubahan core/repository tidak termasuk pengerjaan ini.
Review repository R1–R3 tetap terbuka. Jalankan gate distributed lengkap:
`python -m unittest tests.test_socket tests.test_replication tests.test_cluster tests.test_cluster_processes -v`.

Gate framing: `python -m unittest tests.test_socket -v`.
Gate cluster: TC07–14/18–20 di `docs/testing.md`; framing lulus saja belum berarti
distributed/replication selesai.

## Manda — dashboard dan dokumentasi

- [x] Tulis dashboard demo: Overview, Data Mahasiswa, Data Nilai, Statistik Akademik,
  Benchmark dan Distributed System; dataset demo 500×5 atau input CSV.
- [x] Tulis charts/components, filter, pencarian, pagination, ekspor CSV dan pesan
  empty/error dasar. Implementasi UI ini belum diverifikasi dengan browser tests.
- [ ] Integrasikan data service melalui client coordinator; hapus ketergantungan
  data demo/CSV sebagai sumber utama setelah backend tersedia.
- [ ] Gunakan rules core A–E; hilangkan konversi terpisah A-/B+/B- yang berbeda.
- [ ] Selaraskan benchmark path/kolom: producer `benchmark_results/raw_benchmark.csv`
  memakai mode/workers/elapsed_s; UI saat ini membaca `dashboard/benchmark.csv`
  memakai metode/execution_time. Tambahkan adapter atau response client yang disepakati.
- [ ] Pin dependensi Streamlit/Pandas/NumPy/Plotly setelah smoke test; tambahkan
  import plotly.express pada scope benchmark sebelum pemakaian px.bar.
- [ ] `dashboard/app.py`: navigation overview/data/processing/benchmark/nodes/replication/docs.
- [ ] `pages/`, `components/`, `charts.py`: gunakan response client; tidak membaca DB langsung.
- [ ] Simpan job_id pada session state; submit hanya saat tombol dipicu.
- [ ] Poll status, tampilkan loading/error/offline dan pagination; jangan submit saat refresh.
- [ ] Tampilkan label dataset version/mode; chart dari hasil/raw timing aktual.
- [ ] Uji dengan mock client: satu klik + 3 rerun tetap tepat satu SUBMIT_JOB.
- [ ] Uji error/empty result/timeout agar UI tetap dapat dipakai.
- [ ] Fresh setup perangkat lain; screenshot/video aktual dan user guide.
- [ ] Tulis 4.5, 4.6, 5.5, lampiran; demo utama tetap 500 mahasiswa/2.500 nilai.

Gate UI: TC15–16 dan checklist browser di `docs/testing.md`.
Tambahkan automated UI tests setelah struktur halaman/client disepakati.

## Definition of done setiap PR

- [ ] Checklist item disebutkan di deskripsi PR, beserta command dan hasil test.
- [ ] Test modul sendiri lulus; foundation tetap lulus.
- [ ] Gate yang masih belum diimplementasikan dinyatakan eksplisit.
- [ ] Perubahan kontrak direview provider/consumer terkait.
- [ ] Tidak ada DB, venv, hasil benchmark palsu atau seluruh dataset di log.
- [ ] README/handoff diperbarui bila antarmuka berubah.
