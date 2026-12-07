# Implementation Plan — DPSDPS

**Versi:** 1.1 — revisi dataset dan ownership laporan; estimasi 4 minggu.

> Status implementasi Seli: foundation core/config, single writer, application
> dispatch/persistence, setup CLI dan enam integration tests tersedia. Modul lain
> telah disiapkan sebagai scaffold. Detail dan batas integrasi ada pada
> [IMPLEMENTATION.md](IMPLEMENTATION.md). Checklist fase bersama di bawah tetap
> menjadi acceptance gate tim; tersedianya scaffold tidak berarti fase selesai.

## 1. Pembagian tanggung jawab
| Anggota | Ownership | Deliverable |
|---|---|---|
| Seli | Architecture, core, config, coordinator integration, scripts | Kontrak, shared engine/reducer, writer, integration tests |
| Gina | data_management, schema, repository bersama Seli | Generator, SQLite, validasi, fixture, snapshot akademik |
| Rakha | parallel | Sequential, multiprocessing, benchmark, analisis |
| Nisrina | distributed | TCP protocol, coordinator network/scheduler, worker, replication, peer check |
| Manda | dashboard, docs | Streamlit, grafik, monitoring, screenshot, laporan, video |

Seli dan Nisrina menyepakati batas coordinator: Seli application dispatch dan persistence, Nisrina transport dan scheduling. Gina dan Seli menyepakati repository. Setiap anggota menulis unit test modul sendiri.

### Pembagian pengembangan dan penulisan laporan

Tabel ini juga digunakan pada halaman kedua laporan kelompok.

| Anggota | Tanggung jawab pengembangan | Bagian laporan |
|---|---|---|
| Seli | Koordinator & Integrasi Sistem | BAB I, BAB III (analisis kebutuhan, arsitektur dan integrasi), 4.1, 5.2, pengujian akhir, BAB VI |
| Gina | Dataset & Database | 3.3 Kebutuhan Data, 3.10 Perancangan Basis Data, 4.2 Implementasi Pengelolaan Data, pengujian validasi data |
| Rakha | Implementasi Komputasi Paralel | 4.3 Implementasi Komputasi Paralel, 5.3 Hasil Benchmark dan Analisis Kinerja |
| Nisrina | Implementasi Sistem Terdistribusi | 4.4 Implementasi Sistem Terdistribusi, 5.4 Pengujian Sinkronisasi, Konsistensi dan Analisis Sistem Terdistribusi |
| Manda | Dashboard & Dokumentasi | 4.5 Implementasi Dashboard, 4.6 Prosedur Simulasi, 5.5 Hasil Dashboard, lampiran, screenshot dan video |

BAB II ditulis masing-masing anggota sesuai topiknya dan disatukan oleh Seli.
Gina memasok hasil pengujian validasi untuk 5.2; Seli mengintegrasikan hasilnya.

### Dataset dan skenario benchmark

Referensi konteks: data publik UPNVJ; dataset yang diproses adalah **sintetis**,
bukan data pribadi mahasiswa aktual. Kelompokkan hasil berdasarkan program studi.
Gunakan SQLite, 3 worker node dan mode sequential/multiprocessing/distributed.

| Skenario | Mahasiswa | Mata kuliah | Record nilai | Status |
|---|---|---|---|---|
| Dataset utama | 500 | 5 | 2.500 | Wajib |
| Benchmark tambahan 1 | 1.000 | 5 | 5.000 | Opsional |
| Benchmark tambahan 2 | 2.000 | 5 | 10.000 | Opsional |
| Benchmark tambahan 3 | 10.000 | 5 | 50.000 | Opsional |
| Benchmark tambahan 4 | 20.000 | 5 | 100.000 | Opsional |

Setiap mahasiswa memiliki lima nilai, satu per mata kuliah. Dataset tambahan hanya
untuk skalabilitas dan tidak menggantikan dataset utama dalam demo/pengujian.

### Alur integrasi

1. Seli menetapkan DTO, rules, application dispatch dan writer bersama consumer.
2. Gina menyiapkan 500 mahasiswa/5 mata kuliah/2.500 nilai, validasi, SQLite,
   snapshot immutable dan adapter repository.
3. Rakha memakai snapshot dan shared core untuk sequential/multiprocessing,
   kemudian menyerahkan raw benchmark dan analisis kepada Seli/Manda.
4. Nisrina mengintegrasikan coordinator transport, 3 worker, sinkronisasi snapshot,
   version gate dan task results ke application Seli.
5. Manda memakai client aktual untuk dashboard dan simulasi, mengumpulkan bukti.
6. Seli menjalankan pengujian akhir bersama semua pemilik dan menyatukan laporan.

## 2. Roadmap dan acceptance gates
| Fase | Waktu usulan | Owner | Pekerjaan | Acceptance criteria |
|---|---|---|---|---|
| 1 Foundation | Minggu 1 awal | Seli + semua | Review dokumen, schema, DTO, rules, fixture, repo | Kontrak disetujui; fixture dan smoke test berjalan |
| 2 Data | Minggu 1 | Gina | Generator, CRUD, validation, snapshot | TC01–03 lulus; dataset reproducible |
| 3 Parallel | Minggu 2 | Rakha + Seli | Shared processor, sequential, pool, benchmark | TC04–06 lulus; hasil setara |
| 4 Distributed | Minggu 2 | Nisrina | TCP framing, register, peer, scheduler | TC07–09 lulus dengan fixture |
| 5 Replication | Minggu 3 | Nisrina + Gina | Transfer, checksum, version gate, retry | TC10–14 lulus |
| 6 Dashboard | Minggu 2–3 | Manda | UI mock dahulu, kemudian client aktual | TC15 lulus; tidak hardcoded |
| 7 Integration | Minggu 4 awal | Semua | End-to-end, regression, benchmark final | Semua test wajib lulus |
| 8 Documentation | Minggu 4 akhir | Manda + semua | Laporan, screenshot, video, README | TC16 lulus; fresh setup berhasil |

```mermaid
gantt
    title Roadmap usulan (hari relatif)
    dateFormat YYYY-MM-DD
    axisFormat %d
    section Foundation
    Contract and fixture :a, 2026-12-07, 3d
    section Modules
    Data management :b, after a, 4d
    Parallel processing :c, after b, 7d
    Distributed sockets :d, after a, 11d
    Dashboard mock and integration :e, after a, 18d
    Replication :f, after d, 7d
    section Release
    Integration and tests :g, after f, 4d
    Documentation :h, after g, 3d
```
Tanggal diagram adalah contoh jadwal, bukan deadline resmi. Dashboard dan socket dapat dimulai menggunakan fixture setelah fase 1.

## 3. Checklist implementasi
### Fase 1 — Foundation
- [ ] Buat repository, virtualenv, requirements, .gitignore, config dan package __init__.py.
- [ ] Setujui grading rules, schema, DTO, protocol, ownership dan acceptance criteria.
- [ ] Buat fixture kecil dengan expected output manual, shared processor dan reducer.
- [ ] Siapkan CI pytest dan mock coordinator client.

### Fase 2 — Data
- [ ] Buat migration/schema dan repository; aktifkan FK, WAL dan busy_timeout.
- [ ] Generate dataset utama 500 mahasiswa × 5 mata kuliah = 2.500 nilai dengan seed tetap.
- [ ] Opsional: eksperimen 5.000/10.000/50.000/100.000 nilai, tetap 5 mata kuliah per mahasiswa.
- [ ] Validasi tipe, range, duplikasi dan transaksi rollback.
- [ ] Publish snapshot immutable dengan manifest dan checksum.

### Fase 3 — Parallel
- [ ] Sequential baseline dan multiprocessing spawn-compatible.
- [ ] Partisi per mahasiswa; reducer sum/count dan ranking global.
- [ ] Validasi hasil terhadap fixture dan sequential.
- [ ] Benchmark 5 kali per konfigurasi, simpan raw timing, median, speedup, throughput, efficiency dan environment.
- [ ] Analisis overhead, crossover dan keterbatasan tanpa mengarang hasil.

### Fase 4–5 — Distributed
- [ ] Implementasi framing, recv_exact, request ID, error response dan timeout.
- [ ] Jalankan coordinator dan 3 worker; register, heartbeat, peer status.
- [ ] Transfer snapshot chunked, hash verification, atomic publish dan ACK.
- [ ] Task scheduling, version gate, result transfer, deduplication, retry dan reassignment.
- [ ] Simulasi node offline, reconnect, stale replica dan corrupted transfer.

### Fase 6–8 — Dashboard dan release
- [ ] Overview, Data Management, Processing, Benchmark, Nodes, Replication, Documentation.
- [ ] Integrasikan client TCP; polling job dan node status, error display, pagination.
- [ ] Jalankan regression dan fresh setup pada perangkat lain.
- [ ] Simpan screenshot aktual, raw benchmark CSV, test report, video dan README.

## 4. Test matrix
| ID | Skenario | Expected result |
|---|---|---|
| TC01 | Generate dataset utama dua kali seed sama | 500 mahasiswa, 5 mata kuliah, 2.500 nilai; lima nilai per mahasiswa, isi akademik sama |
| TC02 | Nilai -1/101, NaN, SKS 0, nama kosong | Ditolak; tidak ada partial commit |
| TC03 | NIM duplikat, pasangan nilai duplikat, FK invalid | Constraint menolak |
| TC04 | Fixture nilai 90 (3 SKS), 70 (2 SKS) | IPK 3.2; rata-rata 80; 2 lulus |
| TC05 | Sequential vs pool 2/4/8 | Output ekuivalen, toleransi float 1e-9 |
| TC06 | Dataset utama 2.500 nilai × 5 pengulangan; skala tambahan opsional | Raw times, median dan metrik benar; dataset utama tetap dilaporkan |
| TC07 | Register tiga worker; fragmented TCP frame | Semua terdaftar; pesan utuh |
| TC08 | Distributed job tiga partisi | Ketiga node menerima task pada kondisi sehat; hasil setara sequential |
| TC09 | Peer check langsung | Status dan versi peer diterima |
| TC10 | Publish versi baru dan sync | Tiga replica ACK; checksum dan count cocok |
| TC11 | Ubah satu byte transfer | Snapshot ditolak; versi lama tetap valid |
| TC12 | Task versi yang tidak tersedia | Ditolak; sync sebelum retry |
| TC13 | Hentikan worker saat task berjalan | Offline terdeteksi; task dialihkan atau job gagal jelas bila tidak ada worker |
| TC14 | Kirim hasil duplikat/attempt lama | Hasil dihitung satu kali |
| TC15 | Dashboard refresh saat job berjalan | Status aktual; tidak membuat job duplikat |
| TC16 | Fresh clone dan end-to-end demo | Setup terdokumentasi; screenshot/video aktual |
| TC17 | Ekspor CSV (opsional) | Kolom dan jumlah hasil sesuai |
| TC18 | Frame oversized/JSON invalid | Error aman; server tetap berjalan |
| TC19 | Update primary ketika job aktif | Job tetap membaca snapshot versi awal |
| TC20 | Restart coordinator | Job terinterupsi ditandai FAILED; hasil final tidak parsial |

## 5. Benchmark procedure
Gunakan perangkat yang sama, catat CPU/OS/RAM/Python, seed dan versi snapshot. Jalankan konfigurasi sequential dan pool secara bergantian, lima kali masing-masing, tanpa workload lain yang berat. Ukur perf_counter dari sebelum partition/startup hingga merge selesai; read/write terpisah. Jangan mengecualikan startup pool hanya pada salah satu metode. Laporkan median, variasi (min/max atau IQR), throughput record/s, speedup dan efficiency. Distributed diuji terpisah dengan network/replication overhead dicatat. Jika RAM tidak cukup, hentikan stress test dan dokumentasikan batas.

Dataset utama 2.500 nilai wajib diukur. Multiprocessing boleh lebih lambat akibat
startup process, serialisasi dan merge; laporkan apa adanya. Skala opsional
5.000/10.000/50.000/100.000 nilai diberi label eksperimen skalabilitas terpisah.

## 6. Target cara menjalankan (setelah implementasi)
```bash
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
python -m scripts.setup
python -m distributed.coordinator
```
Terminal terpisah:
```bash
python -m distributed.worker --node-id 1 --port 5001
python -m distributed.worker --node-id 2 --port 5002
python -m distributed.worker --node-id 3 --port 5003
streamlit run dashboard/app.py
```
Jalankan setiap command worker pada terminal berbeda. Dashboard localhost:8501; generate data melalui UI/CLI setelah coordinator aktif. Target helper: `python -m scripts.run_cluster` untuk startup otomatis dan `python -m scripts.run_benchmark` untuk benchmark melalui client. `python -m pytest -q` untuk pengujian. Command merupakan target antarmuka, belum tersedia sebelum coding.

## 7. Git workflow dan definition of done
Branch feature/architecture, feature/data, feature/parallel, feature/distributed, feature/dashboard. PR kecil, review minimal satu anggota, perubahan kontrak direview Seli dan consumer terkait. Merge hanya setelah test lulus. Jangan commit database runtime atau virtualenv.

Done jika: kode terintegrasi, test wajib lulus, tidak ada data hardcoded pada dashboard, hasil tiga mode setara, benchmark aktual tersimpan, error/failure scenario didemonstrasikan, fresh setup berhasil, dokumentasi dan video lengkap. Tidak mensyaratkan speedup >1 karena hasil eksperimen dapat menunjukkan overhead.

## 8. Demo dan dokumentasi
Urutan demo: generate dataset → validasi → sequential → multiprocessing benchmark → start 3 nodes → sync → distributed job → bandingkan hasil → matikan node → amati recovery → dashboard. Simpan screenshot setiap tahap dan catat versi dataset/job ID. Laporan mencakup pendahuluan, arsitektur, implementasi, metodologi benchmark, hasil, analisis konsistensi/failure, batasan dan kesimpulan. Video menunjukkan output aktual, bukan mock.

## 9. Risiko dan keputusan terbuka
| Risiko | Mitigasi / owner |
|---|---|
| Perbedaan kontrak | Fixture dan review awal / Seli |
| SQLite locking | Single writer dan transaksi singkat / Seli–Gina |
| Overhead CPU/RAM | Batasi worker dan ukuran dataset / Rakha |
| Transfer besar / node offline | Chunk, timeout, retry / Nisrina |
| UI rerun / status stale | Job ID dan polling / Manda |

Tim perlu mengesahkan aturan grading, jadwal, perangkat benchmark, jumlah record maksimum, dan apakah demo LAN diwajibkan. Implementasi foundation dicatat di IMPLEMENTATION.md; benchmark aktual belum tersedia.

Referensi internal: [ARCHITECTURE.md](ARCHITECTURE.md), [INTEGRATION.md](INTEGRATION.md), [TODOS.md](../TODOS.md).
