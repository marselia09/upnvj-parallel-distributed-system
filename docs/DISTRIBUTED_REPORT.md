# Implementasi dan pengujian bagian Nisrina

Bagian ini dapat dipindahkan ke subbab 4.4 dan 5.4 laporan kelompok. Ruang
lingkupnya jaringan, worker, scheduler dan replikasi; dashboard, benchmark CLI,
launcher, perubahan core, serta perbaikan repository tidak dikerjakan di sini.

## 4.4 Implementasi Sistem Terdistribusi

### Arsitektur dan batas modul

Coordinator menerima request client melalui TCP, memakai satu instance
CoordinatorApplication dan DataService yang telah tersedia. SingleWriter existing
menyimpan metadata/task/hasil. Worker berjalan sebagai proses Python terpisah dan
membaca snapshot SQLite lokal secara read-only. Tiga worker dapat disimulasikan
pada satu host; ini tidak diklaim sebagai pengujian tiga mesin fisik.

```mermaid
flowchart LR
    Client -->|TCP JSON| Coordinator
    Coordinator -->|existing application/service| Primary[(SQLite primary)]
    Coordinator -->|chunked snapshot / task| W1[Worker 1]
    Coordinator -->|chunked snapshot / task| W2[Worker 2]
    Coordinator -->|chunked snapshot / task| W3[Worker 3]
    W1 --> R1[(Replica read-only)]
    W2 --> R2[(Replica read-only)]
    W3 --> R3[(Replica read-only)]
    W1 <-->|PEER_STATUS| W2
    W2 <-->|PEER_STATUS| W3
```

`distributed/distributed_service.py` menjadi adapter FinalResult. Transport
menyediakan job_id/version melalui thread-local context, tanpa mengubah
core/application. Adapter multiprocessing dan benchmark service tetap menunggu
integrasi pemiliknya; endpoint ini mendukung sequential baseline dan distributed.

### Protocol dan client

`protocol.py` mengirim empat byte panjang unsigned big-endian diikuti JSON UTF-8.
Batas frame 8 MiB. recv_exact membaca hingga jumlah byte lengkap, menolak EOF
prematur. Frame nol/oversized, UTF-8/JSON invalid, duplicate key, nilai nonfinite,
envelope/version invalid ditolak dengan ValueError/subclass.

`client.py` menghasilkan UUID request_id, memeriksa echo dan response type,
memetakan error ke RemoteError(code, retryable), serta membatasi pagination
offset>=0/limit 1–1000. Koneksi memakai timeout dari Settings. GET_JOB melakukan
polling tanpa submit ulang; get_all_results mengambil seluruh halaman hasil.

`server.py` membatasi koneksi aktif menjadi 32. Background executor coordinator
menampung maksimal 16 pekerjaan (empat berjalan, sisanya antre); antrean penuh
menghasilkan BUSY sebelum menciptakan processing job baru. SUBMIT_JOB hanya
menyimpan/mengantrekan job dan langsung mengembalikan ID. Request invalid tidak
mematikan listener dan detail error internal dicatat lokal.

### Worker, heartbeat dan peer

Worker register ke coordinator, mengirim heartbeat setiap dua detik secara
default dan membuka listener sendiri. Registry memakai monotonic clock lokal;
node dianggap offline setelah enam detik. HEARTBEAT membawa informasi registrasi
sehingga worker hidup dapat mendaftar ulang setelah coordinator restart.

PEER_STATUS mengembalikan node_id/status/versions/checksums. CHECK_PEER membuat
worker menghubungi listener worker lain secara langsung. PROCESS_TASK memeriksa
version, rules_hash, attempt, student IDs dan UUID task sebelum memberi ACK.
Perhitungan berjalan di bounded executor worker (dua berjalan, kapasitas empat).
Pembacaan replica memakai SQLite URI mode=ro; worker tidak membuka primary.

### Scheduler dan konsistensi hasil

Scheduler membagi berdasarkan mahasiswa; seluruh nilai seorang mahasiswa tetap
satu partisi. Pada tiga worker sehat dengan dataset utama, ketiganya mendapatkan
task. Hasil diterima hanya jika task_id, node_id dan attempt cocok task RUNNING.
Hasil duplikat/stale di-ACK dengan accepted=false tanpa merge kedua kali.

Timeout default 60 detik; dua retry setelah attempt awal. Retry memprioritaskan
worker sehat lain yang memiliki versi sama. VERSION_MISMATCH memicu sync sebelum
retry; tidak ada worker eligible menghasilkan FAILED dengan alasan jelas.
Metadata tasks disimpan pada schema existing. Reducer dan application existing
memvalidasi coverage/count; hasil final dipublish dalam transaksi atomik.

### Replikasi snapshot dan pengiriman hasil

Transfer memakai request independen TRANSFER_BEGIN/CHUNK/END dengan transfer_id.
Raw chunk maksimal 256 KiB (base64 dalam envelope), offset harus berurutan.
Penerima membatasi 16 transfer aktif, 256 MiB per transfer, dan membersihkan
state kedaluwarsa saat transfer berikutnya dimulai (TTL 120 detik).

END memeriksa byte count dan SHA-256. Snapshot juga melewati integrity_check,
foreign_key_check, manifest version dan count grades. File valid dipublish dengan
atomic rename lalu read-only; ACK diberikan setelah verifikasi. Snapshot versi
lama tidak dihapus dan versi yang sudah ada tidak boleh ditimpa checksum berbeda.
Transfer rusak/offset salah dibuang tanpa mengganti replica valid.

Hasil task selalu dikirim chunked sebagai kind=result. TASK_RESULT menggunakan
transfer_id setelah END, dan coordinator hanya mengambil hasil milik task/attempt
yang cocok. Node yang reconnect atau tertinggal versi terbaru dijadwalkan sync
melalui heartbeat; distributed adapter juga memastikan versi job sebelum dispatch.

### Menjalankan modul Nisrina

Jalankan dari root repo, setiap command pada terminal berbeda. Gunakan python3
di macOS bila virtualenv belum aktif. Setup metadata existing dapat dijalankan
lebih dahulu, tetapi dataset dapat dibuat melalui endpoint coordinator.

```bash
python3 -m distributed.coordinator
python3 -m distributed.worker --node-id 1 --port 5001
python3 -m distributed.worker --node-id 2 --port 5002
python3 -m distributed.worker --node-id 3 --port 5003
```

Setelah semua listener hidup, pada terminal lain:

```bash
python3 -c "from distributed.client import Client; c=Client(); print(c.wait_job(c.request('GENERATE_DATA', {'record_count':2500,'seed':42})['job_id']))"
```

Catat version dari result generate, lalu gunakan angka itu untuk SYNC_REQUEST
dan SUBMIT_JOB. Contoh jika versinya 1:

```bash
python3 -c "from distributed.client import Client; c=Client(); print(c.wait_job(c.request('SYNC_REQUEST', {'version':1})['job_id']))"
python3 -c "from distributed.client import Client; c=Client(); j=c.request('SUBMIT_JOB', {'version':1,'mode':'distributed','options':{}})['job_id']; print(c.wait_job(j)); print(c.get_all_results(j)['statistics'])"
```

GENERATE_DATA mengganti data akademik primary dengan dataset utama sintetis dan
mempublish versi baru. Jalankan hanya ketika memang ingin membuat dataset baru;
job aktif tetap membaca snapshot versi awal. CLI coordinator mendukung
--host/--port/--storage, worker --coordinator-host/--coordinator-port/--storage.

## 5.4 Pengujian Sinkronisasi, Konsistensi dan Analisis

### Metode pengujian

Unit protocol memakai socketpair dan fragmented socket deterministik. Integration
tests memakai TCP loopback dengan port dinamis, temporary storage dan tiga
listener worker. `test_cluster_processes.py` juga menjalankan executable
coordinator dan tiga executable worker sebagai empat OS process. Tidak ada mock
untuk komunikasi tersebut. Semua temporary storage dibersihkan setelah test.

```bash
python3 -m unittest tests.test_socket tests.test_replication tests.test_cluster tests.test_cluster_processes -v
```

| Skenario | Assertion yang dijalankan |
|---|---|
| TC07, framing | Fragmented frame diterima utuh; tiga worker terdaftar melalui TCP |
| TC08 | Ketiga node sehat mendapat task; 500 hasil/2.500 nilai setara sequential |
| TC09 | Worker 1 menghubungi worker 2 langsung; status/version diterima |
| TC10 | Ketiga sync ACK; checksum di worker dibandingkan snapshot primary |
| TC11 | Chunk rusak, offset salah, incomplete/oversized chunk dan konflik versi ditolak; replica lama utuh |
| TC12 | Versi tidak tersedia ditolak; stale registry memicu sync dan retry |
| TC13 | Node mati, node ACK tanpa callback dan semua node offline: retry/reassign atau FAILED jelas |
| TC14 | Duplikat dan stale attempt selama task aktif/selesai tidak menambah hasil |
| TC18 | Invalid frame ditolak dan server tetap menerima request valid |
| Version pinning | Update primary/publish versi baru tidak mengubah pembacaan snapshot lama |
| Restart | Job RUNNING ditandai FAILED/interrupted; hasil kosong; worker hidup mendaftar ulang |
| Queue bound | Kapasitas background penuh menghasilkan BUSY tanpa job baru |

Lihat output test aktual untuk jumlah test terakhir; dokumen ini tidak mengklaim
benchmark kinerja atau dashboard telah diuji. Version pinning di atas menguji
snapshot lama setelah update; belum menguji race update tepat di tengah CPU task.
Kegagalan mid-task direproduksi dengan worker yang ACK namun tidak callback;
uji proses terpisah benar-benar menghentikan proses worker dan menguji reconnect.

### Analisis tantangan dan solusi

1. **Konsistensi data:** snapshot immutable dan version/rules gate menghindari
   campuran versi dalam satu job. Replikasi eventual; worker tertinggal harus sync.
2. **Fault tolerance:** heartbeat/timeouts dan retry terbatas memungkinkan reassign.
   Semua worker mati menyebabkan FAILED, bukan menunggu tanpa batas. Coordinator
   tetap single point of failure; restart tidak melanjutkan job lama otomatis.
3. **Load balancing:** partisi mahasiswa dengan perkiraan beban record membagi
   pekerjaan ke node sehat. Satu mahasiswa tidak dipecah agar IPK tetap benar.
4. **Latency/overhead:** chunk dan callback menambah round trip/serialisasi; ukuran
   dataset 2.500 tidak menjamin distributed lebih cepat. Analisis waktu jaringan
   aktual menunggu eksperimen benchmark pemiliknya.
5. **Exactly-once aggregation:** task_id/attempt/node gate dan reducer mencegah
   hasil retry atau duplikat digabungkan dua kali.

### Batasan dan handoff

- Replica network telah diimplementasikan; repository primary tetap versi Gina.
  Temuan review R1–R3 tetap terbuka dan tidak diperbaiki dalam scope ini.
- Worker/coordinator localhost untuk simulasi jaringan tepercaya; bukan deployment
  produksi dengan TLS/authentication.
- Dashboard, setup/launcher, benchmark CLI dan wiring multiprocessing ditunda
  sesuai arahan; tidak ada perubahan pada file-file tersebut dalam task Nisrina.
- Laporan ini berupa penjelasan implementasi/test, bukan pengganti screenshot
  atau video aktual yang menjadi tanggung jawab dokumentasi.
