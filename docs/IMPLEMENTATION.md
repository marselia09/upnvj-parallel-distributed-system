# Handoff anggota 1

## Keputusan implementasi

- Repo tetap memakai nama saat ini; semua package berada langsung di root.
- `core/application.py` memiliki application dispatch dan persistence. Anggota 4
  memiliki transport di `distributed/coordinator.py` dan background executor bounded.
- Engine adapter: `(records, rules, options) -> FinalResult`. Daftarkan dengan
  `register_engine('multiprocessing' | 'distributed', adapter)`. Sequential internal
  tersedia sebagai baseline shared core; modul parallel anggota 3 tetap scaffold.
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
- Academic schema/CRUD/snapshot anggota 2 tidak diimplementasikan di metadata schema.
- Belum ada benchmark aktual atau klaim acceptance TCP/replikasi/dashboard.

## Urutan integrasi

1. Anggota 2 implementasikan `SnapshotRepository.load_records`, schema akademik,
   snapshot immutable dan generator; gunakan `validate_records` sebelum transaksi.
2. Anggota 3 gunakan `partition_students`, `process_partition`, `reduce_results`.
   Semua nilai mahasiswa harus satu partisi; spawn entrypoint wajib main guard.
3. Anggota 4 buat adapter engine distributed dan transport; deduplicate task/attempt
   sebelum reducer, verifikasi rules_hash/version dan jangan publish hasil parsial.
4. Anggota 5 gunakan TCP client; simpan job ID antar-rerun dan polling status.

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
  yang jelas sampai engine/client anggota 3–4 tersedia; belum merupakan launcher
  cluster/benchmark operasional.
