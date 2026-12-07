# Checklist implementasi tim

Kontrak utama: [INTEGRATION.md](docs/INTEGRATION.md). Cara menguji dan arti
hasil: [testing.md](docs/testing.md). Centang hanya setelah bukti test tersedia.

## Urutan dan dependency

1. Anggota 1 menyediakan core/config (tersedia).
2. Anggota 2 dan 3 dapat mulai dari fixture; anggota 4 mulai dari framing socket.
3. Anggota 2 menyelesaikan snapshot → anggota 4 mengintegrasikan replica/scheduler.
4. Anggota 5 dapat mulai UI dengan mock client, kemudian memakai client aktual.
5. Semua pemilik menjalankan gate integrasi sebelum meminta review/merge.

## Anggota 1 — foundation dan integrator

- [x] DTO di `core/models.py`, rules/config terpusat.
- [x] Shared processor/reducer dan partition per mahasiswa.
- [x] Single writer, metadata schema, application job lifecycle.
- [x] Setup CLI, fixture integration dan recovery restart tests.
- [ ] Review schema/repository bersama anggota 2.
- [ ] Integrasikan adapter multiprocessing/distributed; jangan duplikasi algoritma.
- [ ] Lengkapi launcher cluster dan benchmark CLI setelah modul provider tersedia.
- [ ] Uji startup/background queue, concurrency submit dan error propagation.
- [ ] Jalankan seluruh gate TC01–TC20 bersama pemilik modul.

Gate awal: `python -m unittest tests.test_integration tests.test_processing -v`.
Selesai integrasi jika hasil final atomik, snapshot version tetap, dan engine gagal
tidak meninggalkan hasil parsial. Benchmark memakai endpoint terpisah dari engine
FinalResult; sepakati adapter sebelum menambah mode tersebut.

## Anggota 2 — data, schema, repository

- [ ] Isi `data_management/schema.sql` sesuai schema kontrak; aktifkan FK/WAL/busy_timeout.
- [ ] `generator.generate_dataset(record_count, seed) -> list[GradeRecord]`.
  Seed sama menghasilkan isi sama; jumlah tepat; pasangan mahasiswa/matkul unik.
- [ ] Implementasikan repository `load_records(version, student_ids=None)` dari snapshot.
- [ ] CRUD melalui single writer; gunakan validator sebelum transaksi; rollback seluruh batch.
- [ ] `seed.py`: katalog reproducible; cukup pasangan untuk 1K/10K/100K record.
- [ ] `publish_snapshot(seed) -> DatasetManifest`: academic-only snapshot immutable,
  manifest versi, checksum, byte_size/count; register versi setelah publish sukses.
- [ ] Tambahkan tests SQL duplicate NIM/pair, invalid FK, SKS dan score (TC02–03).
- [ ] Tambahkan test snapshot: primary diperbarui tetapi snapshot lama tetap sama (TC19).

Gate otomatis awal: `python -m unittest tests.test_data -v`.
Gate lanjutan/manual terperinci: `docs/testing.md` baris TC02–03/10/19.
Jangan memakai primary live untuk pemrosesan job.

## Anggota 3 — parallel dan benchmark

- [ ] `parallel/sequential.py`: `run_sequential(records, rules) -> FinalResult`.
- [ ] `parallel/multiprocessing_engine.py`:
  `run_parallel(records, rules, workers) -> FinalResult` memakai spawn,
  `partition_students`, shared processor dan reducer.
- [ ] Tangani empty input, workers positif, dan exception worker secara jelas.
- [ ] `parallel_service.py`: load versi immutable dan adapter engine coordinator.
- [ ] `benchmark.py`: 5 repeat sequential/pool 2/4/8, raw elapsed/read/write time.
- [ ] `metrics.py`: median, throughput, speedup, efficiency (%), environment.
- [ ] Ukur partition/startup/serialisasi/merge secara setara; jangan mengarang speedup.
- [ ] Tambahkan tests perhitungan metrik dengan raw timing buatan dan zero duration.

Gate otomatis: `python -m unittest tests.test_parallel -v`.
Gate TC06: simpan CSV raw aktual 1K/10K/100K dan analisis overhead.

## Anggota 4 — TCP, scheduler, worker, replication

- [ ] `protocol.py`: `recv_exact(sock, size) -> bytes`, `send_message(sock, message)`,
  `receive_message(sock) -> dict`. Framing 4-byte unsigned big-endian; JSON UTF-8.
- [ ] Tolak EOF prematur, frame nol/>8 MiB, UTF-8/JSON invalid dengan `ValueError`
  atau subclass; koneksi socket memakai timeout config.
- [ ] `client.py`: UUID request ID, echo validation, error mapping, pagination.
- [ ] `coordinator.py`: satu application instance; background queue bounded;
  SUBMIT_JOB mengembalikan ID cepat dan GET_JOB hanya polling.
- [ ] Worker register, heartbeat, PEER_STATUS langsung dan replica read-only.
- [ ] Scheduler student-level; task/version/rules gate; dedup task ID + attempt;
  dua retry maksimal dan reassign; tidak ada worker → gagal jelas.
- [ ] Replication: chunk <=256 KiB, offset berurutan, hash/size/integrity/manifest/count
  verification, atomic publish, ACK setelah valid, versi lama dipertahankan.
- [ ] Integrasikan `distributed_service.py` sebagai adapter FinalResult.
- [ ] Implementasikan executable module coordinator/worker dengan main guard.
- [ ] Tambahkan tests real coordinator+3 workers dan skenario failure pada matrix.

Gate framing: `python -m unittest tests.test_socket -v`.
Gate cluster: TC07–14/18–20 di `docs/testing.md`; framing lulus saja belum berarti
distributed/replication selesai.

## Anggota 5 — dashboard dan dokumentasi

- [ ] `dashboard/app.py`: navigation overview/data/processing/benchmark/nodes/replication/docs.
- [ ] `pages/`, `components/`, `charts.py`: gunakan response client; tidak membaca DB langsung.
- [ ] Simpan job_id pada session state; submit hanya saat tombol dipicu.
- [ ] Poll status, tampilkan loading/error/offline dan pagination; jangan submit saat refresh.
- [ ] Tampilkan label dataset version/mode; chart dari hasil/raw timing aktual.
- [ ] Uji dengan mock client: satu klik + 3 rerun tetap tepat satu SUBMIT_JOB.
- [ ] Uji error/empty result/timeout agar UI tetap dapat dipakai.
- [ ] Fresh setup perangkat lain; screenshot/video aktual dan user guide.

Gate UI: TC15–16 dan checklist browser di `docs/testing.md`.
Tambahkan automated UI tests setelah struktur halaman/client disepakati.

## Definition of done setiap PR

- [ ] Checklist item disebutkan di deskripsi PR, beserta command dan hasil test.
- [ ] Test modul sendiri lulus; foundation tetap lulus.
- [ ] Gate yang masih belum diimplementasikan dinyatakan eksplisit.
- [ ] Perubahan kontrak direview provider/consumer terkait.
- [ ] Tidak ada DB, venv, hasil benchmark palsu atau seluruh dataset di log.
- [ ] README/handoff diperbarui bila antarmuka berubah.
