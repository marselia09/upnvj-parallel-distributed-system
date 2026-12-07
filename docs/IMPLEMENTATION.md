# Handoff Seli

## Keputusan implementasi

- Revisi dataset utama: 500 mahasiswa sintetis, lima mata kuliah dan 2.500 nilai;
  referensi konteks publik UPNVJ, pengelompokan program studi dan tiga worker node.
  Kontrak generator tetap berbasis record_count; Gina wajib memenuhi struktur
  500×5 pada input 2500 dan validasi skenario utama sebelum publish.
  Core validator tetap generik untuk fixture kecil. Skala besar hanya opsional;
  pembagian penulisan laporan mengikuti PLAN.md/TODOS.md terbaru.

- Repo tetap memakai nama saat ini; semua package berada langsung di root.
- `core/application.py` memiliki application dispatch dan persistence. Nisrina
  memiliki transport di `distributed/coordinator.py` dan background executor bounded.
- Engine adapter: `(records, rules, options) -> FinalResult`. Daftarkan dengan
  `register_engine('multiprocessing' | 'distributed', adapter)`. Sequential internal
  tersedia sebagai baseline shared core; modul parallel Rakha tetap scaffold.
- `submit_job` menyimpan QUEUED dan mengembalikan ID; transport mengantrekan
  `execute_job(job_id)` di background. Pemanggilan ulang job yang sudah diklaim
  tidak mengeksekusi ulang. Opsi nonkosong ditolak sampai kontrak adapter tersedia.
- `load_records(version)` diinjeksikan oleh pemilik snapshot. Versi job tidak berubah.
  Pemilik data memanggil `register_version` setelah snapshot tervalidasi/dipublish.
- Writer menggunakan queue bounded, satu thread/koneksi, FK/WAL/busy_timeout dan
  rollback callback gagal. Callback tidak boleh commit atau mengembalikan cursor.
- Publisher hasil menyimpan rows/statistik/status SUCCEEDED dalam satu transaksi.
  Startup aplikasi menandai QUEUED/RUNNING lama FAILED/interrupted; buat aplikasi
  tepat satu kali pada startup coordinator, bukan per request.
- DTO `SumCount.sum`/`.count`, ranking berupa daftar student_id, statistik final
  course/program tetap sum/count agar consumer menghitung mean tanpa mean-of-means.
- Grading rules mengikuti usulan kontrak dan tetap perlu pengesahan tim.
- Academic schema/CRUD/snapshot Gina tidak diimplementasikan di metadata schema.
- Belum ada benchmark aktual atau klaim acceptance TCP/replikasi/dashboard.

## Urutan integrasi

1. Gina implementasikan `SnapshotRepository.load_records`, schema akademik,
   snapshot immutable dan generator; gunakan `validate_records` sebelum transaksi.
2. Rakha gunakan `partition_students`, `process_partition`, `reduce_results`.
   Semua nilai mahasiswa harus satu partisi; spawn entrypoint wajib main guard.
3. Nisrina buat adapter engine distributed dan transport; deduplicate task/attempt
   sebelum reducer, verifikasi rules_hash/version dan jangan publish hasil parsial.
4. Manda gunakan TCP client; simpan job ID antar-rerun dan polling status.

## Verifikasi foundation

Panduan terbaru: [testing.md](testing.md), checklist per anggota: [TODOS.md](../TODOS.md).
Foundation: `python -m unittest tests.test_integration tests.test_processing -v`.
Full discovery sekarang mencakup acceptance tests yang sengaja gagal sampai modul
data/parallel/protocol dibuat; bukan command green foundation.

`tests/test_integration.py`: fixture TC04, partition equivalence, ranking,
invalid scores, duplicate partition rejection, writer rollback, atomic job results,
engine failure dan recovery restart. Ini belum menggantikan seluruh TC01–TC20.

Environment lokal saat implementasi Python 3.14; CI menjalankan target Python 3.12.

## Catatan eksekusi

- Branch `feature/architecture`; dokumen awal pengguna dipertahankan.
- RED: integration tests awal gagal karena package core belum tersedia.
- GREEN: enam integration tests lulus dengan standard-library unittest.
- Review menemukan adapter dapat mengembalikan count benar tetapi mahasiswa
  hilang. Regression test dibuktikan gagal dahulu; guard coverage/count/histogram
  ditambahkan, lalu keenam tests lulus.
- Compile check semua package berhasil; setup membuat metadata database;
  `git check-ignore storage/primary.db` mengonfirmasi database runtime diabaikan.
- pytest belum tersedia pada interpreter lokal; CI pytest disiapkan tetapi belum
  dijalankan di GitHub. Tidak ada commit/push otomatis.
- Ruling: gunakan unittest-compatible tests agar verifikasi tetap berjalan tanpa
  instalasi dependency global; file yang sama dapat dikoleksi pytest.
- Ruling: run_cluster/run_benchmark berupa entrypoint dengan pesan dependency
  yang jelas sampai engine/client Rakha dan Nisrina tersedia; belum merupakan launcher
  cluster/benchmark operasional.
