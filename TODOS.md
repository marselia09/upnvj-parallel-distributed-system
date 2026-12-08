# Checklist implementasi tim

Kontrak utama: [INTEGRATION.md](docs/INTEGRATION.md). Cara menguji dan arti
hasil: [testing.md](docs/testing.md). Centang hanya setelah bukti test tersedia.

Status working tree setelah integrasi dan merge origin/main `fc303dd`: **101 tests lulus** pada pengujian lokal;
seluruh engine, benchmark server,
repository dan dashboard terhubung. Pengujian lokal menggunakan Python 3.14,
termasuk protocol, replica transfer, empat OS process, UI AppTest,
timeout/reassignment, dedup/stale attempt, restart/reconnect, launcher dan benchmark CLI. Checklist
implementasi tidak otomatis berarti integrasi UI, laporan lengkap atau seluruh
acceptance scenario sudah selesai. Perubahan lokal belum otomatis ada di GitHub.

## Sinkronisasi update main

- [x] Simpan seluruh perubahan lokal/file baru pada stash
  `ee86462da8ff9c57a579556aed9879b7cba98a6e` sebelum fetch/merge.
- [x] Fetch origin dan fast-forward branch Seli ke origin/main `fc303dd`.
- [x] Terapkan kembali stash tanpa konflik; pertahankan update client dan test
  cleanup dari main, termasuk validasi payload/envelope, echo, error mapping,
  deadline polling dan pagination hasil yang lebih ketat.
- [x] Uji kecocokan API get_results/get_all_results pada server aktual, termasuk
  offset/limit custom, ketiga engine, benchmark, UI dan test proses.
- [x] Stash tetap disimpan sebagai backup; tidak ada push atau commit integrasi otomatis.

## Pilihan implementasi tugas

- **Komputasi paralel: multiprocessing saja**, untuk pengolahan nilai mahasiswa
  menggunakan ProcessPoolExecutor/spawn. Sequential menjadi baseline benchmark.
- Sistem terdistribusi: target minimal dua, yaitu socket client–server dan
  simulasi replication. Implementasi TCP/transfer replica Nisrina sudah tersedia.

## Urutan dan dependency

1. Seli menyediakan core/config (tersedia).
2. Dataset/snapshot Gina dan engine sequential/multiprocessing Rakha sudah tersedia.
3. Nisrina sudah menghubungkan data/snapshot ke coordinator TCP, replica dan scheduler.
4. Adapter multiprocessing/benchmark dan dashboard sudah memakai coordinator TCP
   yang sama; semua mode membaca snapshot version/rules yang sama.
5. Semua pemilik menjalankan gate integrasi sebelum meminta review/merge.

## Prioritas agar aplikasi terpadu dapat dijalankan

Panduan backend manual sudah tersedia di [README — How to run](README.md#how-to-run--backend-sequential-dan-distributed).

- [x] Dokumentasikan prasyarat, setup metadata, coordinator + 3 worker, generate,
  sync, sequential/distributed, hasil yang diharapkan dan troubleshooting.
- [x] Seli + Rakha: adapter multiprocessing/benchmark ke coordinator dan validasi options;
  opsi job dipersist pada job_options, benchmark berjalan sebagai background operation.
- [x] Seli: launcher cluster dan benchmark CLI; test startup/shutdown empat proses,
  port terpakai, input invalid, snapshot TCP, output CSV/JSON dan penolakan overwrite.
- [x] Manda/integrator: dashboard sebagai client backend aktual, rules A–E dan hasil benchmark server.
- [x] Gina + Seli/integrator: perbaiki review R1–R3; regression tests strict ID,
  orphan snapshot dan publish concurrent lintas instance lulus (satu coordinator per primary).
- [ ] Semua: fresh setup target Python 3.12, test UI end-to-end, screenshot/video aktual.

Dashboard sudah mengakses dataset, ketiga engine, benchmark, mutation, replica dan
riwayat job melalui TCP. app.py disesuaikan di tempat dan grafik Manda dipertahankan.
Benchmark CLI mendukung mode lokal lama dan --remote/--include-distributed.

## Bukti run aplikasi terintegrasi

- [x] Setup database idempotent, mempertahankan data utama existing dan snapshot v1.
- [x] Launcher + dashboard aktif pada 5100–5103 dan 8501 tanpa workaround PYTHONPATH.
- [x] Sequential `9dd9a02b-431c-464b-807b-55d3f41df57a`, multiprocessing
  `6b25ab18-8f7d-4f46-89d3-7b5da1ebf866`, distributed
  `ed15d23d-6a7e-4011-b4f6-bab5b90cf772` SUCCEEDED; 500 StudentResult sama.
- [x] Benchmark remote `cdf4ed8e-881a-47e4-8be2-e544cd0c6907` SUCCEEDED;
  lima pengulangan seq/pool 2/4/8 dan seq/distributed dengan batas ukur terpisah.
  Artefak client: `benchmark_results/benchmark_20261208T081021800615Z.csv`, `.json`,
  serta `_distributed.csv`; salinan server berada pada storage/benchmarks.
- [x] Seluruh halaman dashboard diuji terhadap backend demo aktif tanpa error:
  Overview, Data Mahasiswa, Data Nilai, Statistik Akademik, Processing, Benchmark,
  Distributed System dan Documentation. Overview menampilkan 500/2.500/5 dari TCP.
- [x] Test UI real TCP: submit multiprocessing satu kali + tiga rerun tetap satu
  job, benchmark server, edit nilai/version pinning dan backend offline tanpa fallback demo.

## Bukti run demo yang sudah selesai

Pemeriksaan lokal menggunakan Python 3.14 dan snapshot v1. Bagian ini mencatat
smoke test aktual, bukan menyatakan semua gate UI/integrasi telah selesai.

- [x] Environment `.venv` tersedia; pemeriksaan dependency tidak menemukan konflik.
- [x] Launcher menjalankan coordinator pada 5100 dan worker pada 5101/5102/5103;
  ketiganya ONLINE dan memiliki replica snapshot v1.
- [x] Snapshot utama tersedia: 500 mahasiswa, lima mata kuliah dan 2.500 nilai.
- [x] Sequential job `6857158b-616e-4b6b-9e11-fc61df5ea432` SUCCEEDED.
- [x] Distributed job `f40b47d2-8192-406f-b610-622176b3e4bf` SUCCEEDED;
  tiga worker menerima task, masing-masing selesai pada attempt pertama.
- [x] Seluruh 500 StudentResult sequential dan distributed sama untuk snapshot v1.
- [x] Peer check langsung worker 1 → worker 2 berhasil mengembalikan status/versi/checksum.
- [x] Benchmark CLI: 2.500 nilai, lima pengulangan sequential dan pool 2/4/8;
  raw CSV serta report JSON tersimpan pada
  `benchmark_results/benchmark_20261208T053148319256Z.csv` dan `.json`.
- [x] Dashboard demo pada 8501 merespons health check; Overview diuji dengan
  Streamlit AppTest tanpa exception, menampilkan 500 mahasiswa/2.500 nilai/5 matkul.
  Pengujian awal memakai PYTHONPATH; masalah import kemudian diperbaiki pada integrasi live.
- [x] Dashboard memakai snapshot, processing jobs, benchmark dan status node aktual
  melalui TCP; sumber demo/CSV diganti response backend.
- [x] Interaksi submit/poll/no duplicate dan error/offline diverifikasi memakai
  Streamlit AppTest dengan backend coordinator + worker sebagai proses terpisah.
- [ ] Rekam screenshot/video dan verifikasi interaksi browser manual pada perangkat lain.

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
- [x] Tuntaskan R1–R3 pada scope satu coordinator per storage, lengkap dengan
  regression tests. Lock publish berbagi per primary; orphan final tidak ditimpa.
- [x] Adapter distributed terhubung oleh Nisrina melalui application existing;
  shared processor/reducer digunakan tanpa duplikasi algoritma.
- [x] Integrasikan ParallelService, adapter multiprocessing dan BenchmarkService pada coordinator.
- [x] Lengkapi `scripts.run_cluster`: empat proses, readiness, sync, --generate
  eksplisit, port config/override dan cleanup proses milik launcher.
- [x] Lengkapi `scripts.run_benchmark`: snapshot pagination TCP, engine benchmark
  Rakha dijalankan lokal pada CLI, ekspor raw CSV/report JSON dan metadata eksperimen.
- [x] Tambahkan `tests/test_scripts.py` dan How to Run di README untuk kedua script.
- [x] Jalankan launcher dan benchmark pada dataset utama aktual; catat hasil
  processing/replica/peer serta artefak benchmark pada bukti run demo di atas.
- [x] Endpoint RUN_BENCHMARK, GET_JOBS, rules pada GET_STATUS, opsi pada GET_JOB
  dan CLI --remote tersedia; benchmark terpisah dari processing FinalResult.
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
- [x] R1 (tinggi): validasi strict ID pada update/delete; test boolean/string/float
  ditolak tanpa perubahan data.
- [x] R2 (tinggi): recovery snapshot orphan pada crash rename→register; test
  restart→publish berhasil dan versi lama tetap utuh.
- [x] R3 (sedang): koordinasi publisher lintas instance dalam satu coordinator, versi dan temp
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
- [x] Test exception worker dan kesetaraan dataset utama penuh melalui tiga mode.
- [x] `parallel_service.py`: load versi immutable dan adapter engine coordinator.
- [x] `benchmark.py`: generated/records benchmark, 5 repeat sequential/pool 2/4/8
  dan ekspor raw CSV; hasil 2.500 nilai tersedia di `benchmark_results/raw_benchmark.csv`.
- [x] `metrics.py`: median, throughput, speedup, efficiency (%), environment.
- [x] Label compute-only read/write per-run=0; snapshot read dan export diukur
  terpisah pada metadata. Distributed submit→persist diukur sebagai laporan terpisah.
- [x] Simpan environment, seed, rules_hash, snapshot version dan raw timing;
  urutan run bergantian per repeat, tabel dashboard merangkum min/max/median/mean.
- [x] Partition/startup/serialisasi/merge masuk elapsed_s; output benchmark diverifikasi
  terhadap baseline, termasuk regression salah IPK dengan count yang tetap benar.
- [x] Tambahkan tests metrik dasar dan zero duration di `tests/test_metrics.py`.
- [x] Agregasi/medians, jumlah raw run, persistence dan ekspor CSV/JSON diuji
  melalui test_end_to_end dan test_scripts, selain unit metrics.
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
- [x] Smoke test Overview demo dengan Streamlit AppTest dan health endpoint;
  metrik dataset tampil tanpa exception setelah penyesuaian environment PYTHONPATH.
- [x] Perbaiki import charts/components memakai package dashboard; command Streamlit
  dari root berjalan tanpa workaround PYTHONPATH.
- [x] Integrasikan data service melalui client coordinator; hapus ketergantungan
  data demo/CSV sebagai sumber utama setelah backend tersedia.
- [x] Gunakan rules core A–E dari GET_STATUS; hilangkan konversi A-/B+/B- terpisah.
- [x] Benchmark UI memakai response RUN_BENCHMARK/GET_JOB, termasuk raw runs dan
  distributed report; tidak membaca file CSV lokal sebagai sumber utama.
- [x] Pin dependensi Streamlit/Pandas/NumPy/Plotly setelah smoke test; tambahkan
  import plotly.express pada scope benchmark sebelum pemakaian px.bar.
- [x] `dashboard/app.py`: navigation overview/data/processing/benchmark/nodes/replication/docs.
- [x] Components/charts diberi response client melalui backend.py; tidak membaca DB langsung.
- [x] Simpan job_id pada session state; submit hanya saat tombol dipicu.
- [x] Poll job dua detik, error/offline/pagination; refresh tidak submit ulang.
- [x] Label snapshot version/mode/rules_hash; chart dari raw timing aktual.
- [x] Uji dengan backend nyata: satu klik + 3 rerun tetap tepat satu processing job.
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
