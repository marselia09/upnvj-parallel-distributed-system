# Student Processing System — DPSDPS

Dataset utama: **500 mahasiswa sintetis × 5 mata kuliah = 2.500 nilai**,
referensi konteks publik UPNVJ, pengelompokan program studi, SQLite dan tiga
worker node. Mode sequential, multiprocessing dan distributed. Benchmark
5.000/10.000/50.000/100.000 nilai bersifat opsional untuk skalabilitas.

Rancangan lengkap: [PLAN](docs/PLAN.md), [arsitektur](docs/ARCHITECTURE.md),
[kontrak](docs/INTEGRATION.md), [handoff implementasi](docs/IMPLEMENTATION.md).

Mulai pengerjaan anggota dari [TODOS.md](TODOS.md); command, oracle, dan gate
acceptance tersedia di [panduan test](docs/testing.md).

## Implementasi komputasi paralel yang dipilih: Multiprocessing

Proyek ini memilih **satu metode untuk memenuhi ketentuan komputasi paralel,
yaitu multiprocessing**, untuk proses **pengolahan data nilai akademik mahasiswa**.
Implementasi ada di `parallel/multiprocessing_engine.py`, menggunakan
`concurrent.futures.ProcessPoolExecutor` dengan context `spawn`.

Alur pemrosesan:

1. Dataset utama berisi 2.500 nilai dari 500 mahasiswa dan lima mata kuliah.
2. `partition_students` membagi pekerjaan berdasarkan mahasiswa; seluruh nilai
   seorang mahasiswa tetap berada dalam satu partisi.
3. Beberapa process menjalankan shared `process_partition` secara bersamaan
   untuk menghitung IPK simulasi, rata-rata nilai, jumlah mata kuliah lulus,
   histogram dan statistik mata kuliah/program studi.
4. `reduce_results` menggabungkan sum/count dan hasil mahasiswa, lalu menyusun
   ranking global dengan aturan nilai yang sama untuk semua process.

| Komponen | File |
|---|---|
| Pembanding sequential | `parallel/sequential.py` |
| Engine multiprocessing | `parallel/multiprocessing_engine.py` |
| Pembagian dan perhitungan nilai | `core/grade_processor.py` |
| Penggabungan hasil dan ranking | `core/reducer.py` |
| Pengukuran berulang | `parallel/benchmark.py` |
| Execution time, speedup, throughput dan efficiency | `parallel/metrics.py` |

Sequential menjadi baseline pembanding. Benchmark memakai lima pengulangan dan
pool 2/4/8 process; overhead startup, serialisasi dan merge termasuk waktu engine.
Multiprocessing boleh lebih lambat pada 2.500 nilai dan harus dianalisis apa adanya.
Jumlah process pool berbeda dari tiga worker node distributed.

## Implementasi sistem terdistribusi

Untuk ketentuan minimal dua implementasi terdistribusi, proyek menggunakan:

1. **Socket Programming (Client–Server):** client mengirim request ke coordinator,
   coordinator mengirim task ke worker melalui TCP JSON length-prefixed.
2. **Simulasi Replication:** snapshot SQLite akademik dikirim ke tiga worker;
   checksum dan versi diverifikasi sebelum dipakai memproses task.

Komunikasi peer, heartbeat, retry/reassignment dan transfer snapshot sudah tersedia
di `distributed/`. Worker membaca replica lokal read-only; coordinator menerima
hasil melalui transfer terverifikasi sebelum shared reducer menggabungkannya.
Dokumentasi implementasi dan pengujian: [bagian 4.4/5.4](docs/DISTRIBUTED_REPORT.md).

## Status implementasi

Status working tree setelah integrasi seluruh service (belum otomatis berarti
perubahan telah di-commit/push):

| Pemilik | Tersedia | Pekerjaan lanjutan |
|---|---|---|
| Seli | Core, writer, persisted job options, tiga engine, launcher + dashboard dan benchmark remote CLI | Fresh setup target 3.12, laporan dan bukti demo |
| Gina | Generator 500×5, SQLite, snapshot, repository dan perbaikan R1–R3 dengan regression tests | Bukti laporan dan validasi lintas perangkat |
| Rakha | ParallelService terhubung, benchmark server, raw timing/metadata dan pengukuran distributed terpisah | Analisis hasil eksperimen dan skala opsional |
| Nisrina | Protocol/client, coordinator TCP, bounded executor, worker, scheduler, heartbeat, replication dan distributed adapter | Bukti demo/screenshot bersama tim; pengujian LAN bila diperlukan |
| Manda | app.py/grafik dipertahankan; data TCP, rules A–E, submit/poll job, benchmark aktual dan monitoring node | Screenshot/video dan laporan akhir |

Dashboard memakai snapshot dan hasil job coordinator melalui TCP, tanpa fallback
data demo/CSV. Alamat backend dapat diatur di sidebar; rules A–E berasal dari
GET_STATUS. Hasil eksperimen server tersimpan di `storage/benchmarks/<experiment_id>/`
dan ditampilkan/dapat diunduh melalui UI. CSV eksperimen lama tetap dipertahankan.

## Yang perlu disiapkan

| Kebutuhan | Keterangan |
|---|---|
| Python | Target 3.12; verifikasi lokal terakhir menggunakan Python 3.14 |
| Root repository | Semua command dijalankan dari folder yang berisi README.md, bukan dari `tests/` |
| Virtual environment | `.venv`; aktifkan pada setiap terminal |
| Database | SQLite bawaan Python, tanpa server MySQL/PostgreSQL atau konfigurasi password |
| Storage | Folder lokal yang dapat ditulis untuk primary, snapshot dan replica; dibuat otomatis |
| Port | Default 5000–5003; contoh terintegrasi memakai 5100–5103 agar tidak bentrok AirPlay macOS; UI 8501 |
| Terminal | Satu launcher cukup; terminal tambahan untuk CLI opsional |
| Dataset | Dibuat melalui GENERATE_DATA: 500 mahasiswa sintetis, lima mata kuliah, 2.500 nilai |

Database runtime dan `.venv` tidak disimpan di GitHub. Fresh clone tidak membawa
dataset siap pakai. Storage default `storage/` relatif terhadap root repo;
`DPSDPS_STORAGE` dapat mengganti root storage bila diset pada terminal terkait.

## How to run — backend sequential dan distributed

Dashboard dan terminal/client TCP sudah mengakses backend yang sama. Jalankan
setup lalu launcher berikut untuk membuka aplikasi terpadu.

```bash
source .venv/bin/activate
python -m scripts.setup
python -m scripts.run_cluster --port 5100 --worker-ports 5101 5102 5103 --dashboard
```

Buka **http://127.0.0.1:8501**. Launcher mengatur alamat backend dashboard otomatis.
Pilih snapshot di sidebar, lalu gunakan menu Processing, Benchmark atau Distributed
System. Monitor job melakukan polling setiap dua detik; rerun tidak submit ulang.
Jika snapshot baru dipublish, klik **Gunakan snapshot terbaru** untuk berpindah versi.

### Pilihan cepat — satu launcher untuk empat proses

Setelah setup environment pada langkah 1, jalankan:

```bash
# Pemakaian pertama: buat/ganti dataset utama dan sync ke tiga worker
python -m scripts.run_cluster --generate
```

Tunggu `Cluster ready`. Coordinator dan tiga worker dijalankan otomatis; tidak
perlu menjalankan langkah manual 2–5 sekaligus. Gunakan terminal lain untuk
client processing atau benchmark. Hentikan dengan Ctrl+C pada terminal launcher;
launcher menghentikan hanya proses yang dimulainya, termasuk saat startup gagal.
Port yang sudah dipakai proses lain ditolak, bukan diambil alih.

Untuk mempertahankan dataset/snapshot existing:

```bash
python -m scripts.run_cluster
```

Tanpa `--generate`, launcher tidak membuat atau mengganti dataset. Jika snapshot
sudah ada, versi terbaru disinkronkan; jika belum ada, cluster hidup tanpa dataset
dan menampilkan petunjuk GENERATE_DATA. `--generate` sengaja bersifat eksplisit
karena mengganti data akademik primary dan mempublish versi baru.

Port worker default mengikuti `config/nodes.json`; override bila diperlukan:

```bash
python -m scripts.run_cluster --port 5100 --worker-ports 5101 5102 5103 --storage storage/demo --generate
```

Client kemudian memakai `Client(port=5100)`, dan benchmark memakai `--port 5100`.
Pilihan lengkap: `python -m scripts.run_cluster --help`.
Langkah berikut tetap tersedia untuk menjalankan setiap proses secara manual.

### 1. Setup environment dan database (sekali)

macOS/Linux:

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m scripts.setup
```

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m scripts.setup
```

`scripts.setup` membuat schema akademik/metadata dan dataset 500×5 jika primary
kosong. Data existing tidak ditimpa; snapshot terbaru diverifikasi atau versi baru
dipublish jika primary valid berubah. Setup dijalankan sebelum cluster, satu
coordinator per storage. Langkah generate manual dapat dilewati jika snapshot sudah
tersedia. Bila `python` tidak ditemukan di macOS, gunakan `python3` atau aktifkan `.venv`.

### 2. Terminal 1 — coordinator

```bash
source .venv/bin/activate
python -m distributed.coordinator
```

Tunggu `Coordinator listening on ('127.0.0.1', 5000)`. Biarkan terminal ini hidup.
Pada Windows, ganti perintah aktivasi dengan `.venv\Scripts\Activate.ps1`.

### 3. Terminal 2–4 — tiga worker

Aktifkan virtualenv pada setiap terminal, lalu jalankan satu worker per terminal:

```bash
# Terminal 2
source .venv/bin/activate
python -m distributed.worker --node-id 1 --port 5001
```

```bash
# Terminal 3
source .venv/bin/activate
python -m distributed.worker --node-id 2 --port 5002
```

```bash
# Terminal 4
source .venv/bin/activate
python -m distributed.worker --node-id 3 --port 5003
```

Setiap worker harus menampilkan `Worker ... listening on ...`. Coordinator harus
aktif lebih dahulu agar registrasi startup berhasil. Replica default disimpan di
`storage/replicas/node_<id>/replicas/`, terpisah dari primary coordinator.

### 4. Terminal 5 — cek koneksi dan buat dataset

```bash
source .venv/bin/activate
python -c "from distributed.client import Client; print(Client().request('GET_STATUS'))"
```

Expected: tiga node dengan status `ONLINE`. Kemudian generate dataset:

```bash
python -c "from distributed.client import Client; c=Client(); j=c.request('GENERATE_DATA', {'record_count':2500,'seed':42})['job_id']; print(c.wait_job(j))"
```

Expected: `status='SUCCEEDED'`, result memuat `record_count=2500`, `version`,
`byte_size` dan `sha256`. Generate mengganti data akademik primary dan membuat
snapshot versi baru; jalankan saat memang ingin membuat dataset baru. Untuk
memakai snapshot yang sudah ada setelah restart, cukup cek GET_STATUS dan lewati
generate. Snapshot lama dipertahankan untuk job versi sebelumnya.

Primary berada di `storage/primary.db`, snapshot di
`storage/snapshots/dataset_vN.db`. Tidak perlu membuat file DB manual.

### 5. Sync snapshot terbaru ke worker

Command ini mengambil nomor versi terbaru secara otomatis:

```bash
python -c "from distributed.client import Client; c=Client(); v=c.request('GET_STATUS')['versions'][-1]['version']; j=c.request('SYNC_REQUEST', {'version':v})['job_id']; print(c.wait_job(j))"
```

Expected: `SUCCEEDED`, tiga node `SYNCED` dan checksum masing-masing sesuai snapshot.
Worker juga mencoba menyusul versi terbaru melalui heartbeat; explicit sync ini
memastikan tiga ACK tersedia sebelum demo processing.

### 6. Jalankan sequential sebagai baseline

```bash
python -c "from distributed.client import Client; c=Client(); v=c.request('GET_STATUS')['versions'][-1]['version']; j=c.request('SUBMIT_JOB', {'version':v,'mode':'sequential','options':{}})['job_id']; print(c.wait_job(j)); r=c.get_all_results(j); print('Mahasiswa:',len(r['rows'])); print(r['statistics'])"
```

Expected: `SUCCEEDED`, 500 hasil mahasiswa, `record_count=2500` dan ranking global.
Simpan job_id yang tercetak jika ingin mengambil hasil kembali.

### 7. Jalankan distributed

```bash
python -c "from distributed.client import Client; c=Client(); v=c.request('GET_STATUS')['versions'][-1]['version']; j=c.request('SUBMIT_JOB', {'version':v,'mode':'distributed','options':{}})['job_id']; print(c.wait_job(j)); r=c.get_all_results(j); print('Mahasiswa:',len(r['rows'])); print(r['statistics'])"
```

Expected: `SUCCEEDED`, tiga task pada kondisi node sehat, 500 hasil mahasiswa dan
2.500 nilai diproses. Hasil harus setara sequential pada snapshot/rules yang sama.
SUBMIT_JOB memberi job_id cepat; wait_job hanya melakukan GET_JOB, bukan submit ulang.
Untuk membaca job yang sudah ada, ganti JOB_ID berikut dengan ID aktual:

```bash
python -c "from distributed.client import Client; print(Client().request('GET_JOB', {'job_id':'JOB_ID'}))"
```

### 8. Cek peer dan simulasikan node offline

Contoh worker 1 menghubungi worker 2 langsung:

```bash
python -c "from distributed.client import Client; print(Client(port=5001).request('CHECK_PEER', {'host':'127.0.0.1','port':5002}))"
```

Hentikan satu worker dengan Ctrl+C, tunggu sekitar enam detik, lalu GET_STATUS
akan menunjukkan `OFFLINE`. Jalankan job distributed lagi: node sehat digunakan;
task gagal/timeout memiliki maksimal dua retry. Jika semua worker offline, job
berstatus FAILED dengan alasan jelas. Jalankan command worker semula untuk reconnect.

Untuk menghentikan demo, Ctrl+C worker satu per satu, kemudian coordinator.

## Menjalankan multiprocessing dan benchmark CLI

Engine multiprocessing sudah tersedia sebagai library dan diuji pool 2/4/8:

```bash
python -m unittest tests.test_parallel tests.test_metrics -v
```

Ketiga mode SUBMIT_JOB tersedia. Multiprocessing memakai options `{'workers':2}`;
options tersimpan bersama job. Benchmark dapat dijalankan di server melalui UI
atau CLI:

```bash
# Benchmark background pada coordinator 5100
python -m scripts.run_benchmark --port 5100 --remote

# Tambahkan sequential vs distributed, dilaporkan dengan timing boundary terpisah
python -m scripts.run_benchmark --port 5100 --remote --include-distributed

# Alternatif eksplisit: fetch TCP lalu benchmark lokal pada CLI (tanpa --remote)
python -m scripts.run_benchmark --port 5100

# Snapshot/configuration/output tertentu; default lima pengulangan
python -m scripts.run_benchmark --port 5100 --remote --version 1 --workers 2 4 8 --repeats 5 --output benchmark_results/experiment_01.csv
```

Versi default adalah snapshot terbaru pada awal fetch; ganti `--version 1` dengan
versi aktual bila memakai contoh kedua. Tidak ada generate implisit jika dataset
kosong. Pada mode lokal (tanpa --remote), proses benchmark:

1. GET_STATUS memilih manifest, DATA_QUERY mengambil snapshot versi tetap melalui
   pagination TCP. CLI tidak membuka primary SQLite secara langsung.
2. Sequential dan multiprocessing dijalankan **lokal pada proses/mesin CLI**,
   memakai `run_benchmark_records` milik Rakha dan rules dari config repo yang sama.
   Ini bukan remote benchmark job coordinator atau benchmark distributed.
3. CSV raw dan JSON report disimpan; output default memakai timestamp unik di
   `benchmark_results/`. Jika CSV/JSON tujuan sudah ada, pilih nama lain.
4. Report mencatat median, speedup, throughput, efficiency, environment,
   dataset version/seed/checksum, rules_hash dan lokasi eksekusi.

`elapsed_s` mengukur engine (termasuk startup pool/partition/merge). Single TCP
fetch dan ekspor CSV diukur terpisah pada environment JSON. Kolom read_s/write_s
per-run tetap nol karena setiap run memakai record yang sudah ada di memori.
Run sequential/pool dilakukan bergantian per repeat dan hasil divalidasi terhadap
baseline sebelum timing dianggap valid. Pada --remote, endpoint RUN_BENCHMARK
mengembalikan job ID dan CLI polling GET_JOB; hasil CSV/JSON diunduh setelah SUCCEEDED.
Snapshot read/export diukur terpisah dalam metadata. Tambahan distributed mengukur
submit coordinator hingga persistence final, termasuk TCP worker; polling client
tidak termasuk. Raw distributed disimpan terpisah agar tidak mencampur batas ukur.

Tidak perlu tiga worker untuk benchmark lokal ini; cukup coordinator yang
memiliki snapshot. CSV hasil benchmark terdahulu tetap tersedia pada
`benchmark_results/raw_benchmark.csv`. Pilihan lengkap:
`python -m scripts.run_benchmark --help`.

## Menjalankan dashboard live secara terpisah

Dependensi sudah dipin dalam requirements. Jika tidak memakai flag --dashboard:

```bash
python -m pip install -r requirements.txt
DPSDPS_PORT=5100 python -m streamlit run dashboard/app.py
```

Buka `http://localhost:8501`. Pada Windows atur `$env:DPSDPS_PORT="5100"` sebelum
command Streamlit, atau ubah Coordinator port pada sidebar. Tidak perlu PYTHONPATH.
app.py dan grafik asli disesuaikan di tempat; backend adapters di dashboard/backend.py,
kontrol job di dashboard/views.py. Semua data dan benchmark berasal dari response TCP.

Alur UI: pilih snapshot → validasi/generate jika perlu → Processing (sequential,
multiprocessing, distributed) → lihat hasil/ranking pada Monitor job → Benchmark
→ Distributed System untuk sync/status/peer. Data Nilai memiliki form update nilai
yang mempublish snapshot baru; snapshot lama tidak berubah. Saat backend mati,
UI menampilkan error koneksi, bukan angka demo.

## Pengujian dan troubleshooting

```bash
# Semua test backend yang tersedia
python -m unittest discover -s tests -v
# Atau setelah pytest terpasang
python -m pytest -q

# Gate Nisrina: protocol, transfer, cluster dan empat OS process
python -m unittest tests.test_socket tests.test_replication tests.test_cluster tests.test_cluster_processes -v

# Gate scripts Seli: launcher, benchmark TCP dan cleanup proses
python -m unittest tests.test_scripts -v
```

Pemeriksaan terakhir: **101 tests lulus** pada Python 3.14 setelah merge origin/main
`fc303dd`; termasuk validasi client, coordinator +
tiga worker sebagai OS process, corrupted transfer, timeout/reassignment,
dedup/stale attempt, peer, reconnect, restart, seluruh engine, benchmark remote,
regression repository dan interaksi UI Streamlit AppTest melawan empat OS process.
Test memakai temporary database
dan port dinamis; tidak memerlukan cluster manual yang sedang hidup.

| Masalah | Yang diperiksa |
|---|---|
| `python: command not found` | Aktifkan virtualenv; di macOS gunakan python3 untuk membuatnya |
| `No module named tests/...` | Jalankan dari root repo, bukan dari dalam folder tests |
| `Connection refused` saat worker/client | Coordinator sudah hidup dan alamat/port cocok |
| `Address already in use` | Hentikan proses lama atau pilih port lain; jangan menjalankan dua coordinator untuk storage sama |
| `versions` kosong / indeks versi tidak ada | Generate dataset dan tunggu SUCCEEDED sebelum sync/process |
| `NODE_OFFLINE` / job FAILED | Cek status worker, replica version, rules dan error pada GET_JOB |
| Dashboard menunjuk port salah | Set Coordinator host/port di sidebar, atau DPSDPS_HOST/DPSDPS_PORT saat startup |

Bila port 5000 terpakai, coordinator dapat dijalankan dengan `--port 5100`.
Worker harus memakai `--coordinator-port 5100`, dan client memakai
`Client(port=5100)`. `--host`, `--storage`, dan alamat coordinator worker tersedia
melalui `--help` pada module executable masing-masing.

## Status akhir integrasi dan sisa dokumentasi

Data, tiga mode processing, benchmark, replica dan dashboard sudah terhubung.
Perbaikan review R1–R3 sudah memiliki regression tests. Pekerjaan lanjutan tim:

| Pemilik | Persiapan berikutnya |
|---|---|
| Seli | Fresh setup pada target Python 3.12/perangkat lain, final review dan penyatuan laporan |
| Rakha | Analisis raw benchmark aktual dan skala tambahan opsional |
| Manda | Screenshot/video browser aktual dan laporan 4.5/4.6/5.5 |
| Gina + Nisrina | Dokumentasi data/replica dan demo failure/LAN bila diwajibkan |
| Semua | Pengesahan rules, laporan dan review PR |

Pekerjaan tersebut dicatat pada [TODOS.md](TODOS.md). Task scripts Seli sudah
diselesaikan; dashboard dan modul anggota lain tetap mengikuti ownership masing-masing.
Arsitektur utama tidak perlu dirombak.

## Ownership

| Anggota | Modul |
|---|---|
| Seli | config, core, application dispatch/persistence, scripts, integration tests |
| Gina | data_management, academic schema/snapshot dan implementasi repository |
| Rakha | parallel, benchmark dan metrics |
| Nisrina | distributed TCP, scheduler, heartbeat, replication |
| Manda | dashboard dan dokumentasi demo |

Coordinator application di `core/application.py`; transport tersedia di
`distributed/coordinator.py`. Worker membaca replica lokal read-only. Dashboard
terhubung melalui client; penulisan primary tetap melalui single writer.
