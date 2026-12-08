# Eksekusi integrasi TCP dan seluruh service

Mengikuti kontrak INTEGRATION.md: localhost default, satu primary writer,
snapshot immutable, tiga worker dan multiprocessing spawn.

1. Protocol/client: strict JSON envelope, UUID/echo, 8 MiB frame, timeout,
   pagination; server bounded connection handling dengan error response aman.
2. Replication: penerima transfer ber-state/lock, chunk 256 KiB, hash/size,
   SQLite integrity/FK/manifest/count, atomic immutable publish; hasil task juga
   ditransfer chunked sehingga tidak tergantung ukuran frame.
3. Worker: listener, bounded task executor, ACK cepat, callback result/error,
   heartbeat/register ulang dan PEER_STATUS. Replica dibaca melalui SQLite ro.
4. Coordinator: satu aplikasi+DataService, bounded background executor, registry
   node berdasar monotonic heartbeat; scheduler student partitions, attempt gate,
   retry/reassign maksimal dua kali, hasil final hanya dipublish atomik.
5. Wiring dibatasi scope Nisrina: adapter distributed memakai application/core
   yang ada; coordinator menyediakan generate/query/validate/mutation/sync lewat
   data service existing. Adapter multiprocessing/benchmark, dashboard, setup dan
   launcher tetap pekerjaan pemilik modul masing-masing.
6. Review repository R1–R3 tetap terbuka; perbaikannya di luar scope Nisrina.
7. Verifikasi: existing protocol tests, transfer corruption/offset/version,
   real TCP coordinator+3 worker, late result dedup/retry, offline/reconnect,
   snapshot version job, database 2500 dan regression suite. Tulis bukti pada
   docs/DISTRIBUTED_REPORT.md (4.4/5.4), update README/TODOS.

Operation jobs generate/sync/mutation disimpan terpisah dari processing jobs;
GET_JOB tetap satu antarmuka polling. Hasil benchmark mencatat environment,
seed/version/rules_hash dan read/write terpisah adalah scope Rakha. Shutdown menunggu executor
sebelum writer ditutup. Tidak ada commit/push otomatis.
