# Checklist implementasi tim

Kontrak utama: [INTEGRATION.md](docs/INTEGRATION.md). Cara menguji dan arti
hasil: [testing.md](docs/testing.md). Centang hanya setelah bukti test tersedia.

## Urutan dan dependency

1. Seli menyediakan core/config (tersedia).
2. Gina dan Rakha dapat mulai dari fixture; Nisrina mulai dari framing socket.
3. Gina menyelesaikan snapshot → Nisrina mengintegrasikan replica/scheduler.
4. Manda dapat mulai UI dengan mock client, kemudian memakai client aktual.
5. Semua pemilik menjalankan gate integrasi sebelum meminta review/merge.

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
- [ ] Review schema/repository bersama Gina.
- [ ] Integrasikan adapter multiprocessing/distributed; jangan duplikasi algoritma.
- [ ] Lengkapi launcher cluster dan benchmark CLI setelah modul provider tersedia.
- [ ] Uji startup/background queue, concurrency submit dan error propagation.
- [ ] Jalankan seluruh gate TC01–TC20 bersama pemilik modul.
- [ ] Tulis BAB I, BAB III kebutuhan/arsitektur/integrasi, 4.1, 5.2 dan BAB VI;
  satukan BAB II, hasil validasi Gina serta pengujian akhir semua anggota.

Gate awal: `python -m unittest tests.test_integration tests.test_processing -v`.
Selesai integrasi jika hasil final atomik, snapshot version tetap, dan engine gagal
tidak meninggalkan hasil parsial. Benchmark memakai endpoint terpisah dari engine
FinalResult; sepakati adapter sebelum menambah mode tersebut.

## Gina — data, schema, repository

- [ ] Isi `data_management/schema.sql` sesuai schema kontrak; aktifkan FK/WAL/busy_timeout.
- [ ] `generator.generate_dataset(record_count, seed) -> list[GradeRecord]`.
  Seed sama menghasilkan isi sama; jumlah tepat; pasangan mahasiswa/matkul unik.
  Pada input 2500: tepat 500 mahasiswa, 5 mata kuliah, lima nilai per mahasiswa.
- [ ] Implementasikan repository `load_records(version, student_ids=None)` dari snapshot.
- [ ] CRUD melalui single writer; gunakan validator sebelum transaksi; rollback seluruh batch.
- [ ] `seed.py`: katalog lima mata kuliah dan program studi reproducible; dataset
  utama 500 mahasiswa/2.500 nilai, skala tambahan hanya opsional.
- [ ] `publish_snapshot(seed) -> DatasetManifest`: academic-only snapshot immutable,
  manifest versi, checksum, byte_size/count; register versi setelah publish sukses.
- [ ] Tambahkan tests SQL duplicate NIM/pair, invalid FK, SKS dan score (TC02–03).
- [ ] Tambahkan test snapshot: primary diperbarui tetapi snapshot lama tetap sama (TC19).
- [ ] Validasi kelengkapan dataset utama di data service sebelum publish; jangan
  membatasi validator core generik sehingga fixture kecil menjadi invalid.
- [ ] Tulis 3.3, 3.10, 4.2 dan hasil pengujian validasi data untuk diintegrasikan ke 5.2.

Gate otomatis awal: `python -m unittest tests.test_data -v`.
Gate lanjutan/manual terperinci: `docs/testing.md` baris TC02–03/10/19.
Jangan memakai primary live untuk pemrosesan job.

## Rakha — parallel dan benchmark

- [ ] `parallel/sequential.py`: `run_sequential(records, rules) -> FinalResult`.
- [ ] `parallel/multiprocessing_engine.py`:
  `run_parallel(records, rules, workers) -> FinalResult` memakai spawn,
  `partition_students`, shared processor dan reducer.
- [ ] Tangani empty input, workers positif, dan exception worker secara jelas.
- [ ] `parallel_service.py`: load versi immutable dan adapter engine coordinator.
- [ ] `benchmark.py`: dataset utama 2.500 nilai, 5 repeat sequential/pool 2/4/8,
  raw elapsed/read/write time; jumlah process pool bukan jumlah node distributed.
- [ ] `metrics.py`: median, throughput, speedup, efficiency (%), environment.
- [ ] Ukur partition/startup/serialisasi/merge secara setara; jangan mengarang speedup.
- [ ] Tambahkan tests perhitungan metrik dengan raw timing buatan dan zero duration.
- [ ] Tulis 4.3 dan 5.3 berdasarkan raw benchmark aktual; jelaskan overhead.

Gate otomatis: `python -m unittest tests.test_parallel -v`.
Gate TC06: simpan CSV raw aktual 2.500 nilai wajib dan analisis overhead;
5.000/10.000/50.000/100.000 nilai opsional untuk skalabilitas.

## Nisrina — TCP, scheduler, worker, replication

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
- [ ] Tulis 4.4 dan 5.4: sinkronisasi, konsistensi dan analisis sistem terdistribusi.

Gate framing: `python -m unittest tests.test_socket -v`.
Gate cluster: TC07–14/18–20 di `docs/testing.md`; framing lulus saja belum berarti
distributed/replication selesai.

## Manda — dashboard dan dokumentasi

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
