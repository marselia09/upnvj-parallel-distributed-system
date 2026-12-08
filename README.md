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

Status working tree setelah implementasi bagian Nisrina (belum otomatis berarti
perubahan telah di-commit/push):

| Pemilik | Tersedia | Pekerjaan lanjutan |
|---|---|---|
| Seli | Shared core, single writer, metadata, job lifecycle dan foundation tests | Integrasi akhir semua mode/UI, launcher dan fresh setup |
| Gina | Generator 500×5, SQLite, pengelolaan data, validasi, snapshot immutable dan versioned reads; dipakai coordinator TCP | Perbaikan temuan review R1–R3 dan bukti laporan |
| Rakha | Sequential, multiprocessing spawn, metrics, benchmark dan raw CSV | `parallel_service.py`, adapter coordinator, metadata eksperimen dan analisis |
| Nisrina | Protocol/client, coordinator TCP, bounded executor, worker, scheduler, heartbeat, replication dan distributed adapter | Bukti demo/screenshot bersama tim; pengujian LAN bila diperlukan |
| Manda | Dashboard demo, grafik, filter, pagination dan ekspor CSV | Integrasi client/backend, grading rules bersama dan sumber benchmark aktual |

Dashboard saat ini memakai dataset demo atau CSV, belum response coordinator.
Konversi grade dashboard belum sama dengan rules core A–E dan harus diselaraskan.
Raw benchmark tersedia di `benchmark_results/raw_benchmark.csv`; dashboard masih
mengharapkan `dashboard/benchmark.csv` dengan format kolom berbeda.

## Yang perlu disiapkan

| Kebutuhan | Keterangan |
|---|---|
| Python | Target 3.12; verifikasi lokal terakhir menggunakan Python 3.14 |
| Root repository | Semua command dijalankan dari folder yang berisi README.md, bukan dari `tests/` |
| Virtual environment | `.venv`; aktifkan pada setiap terminal |
| Database | SQLite bawaan Python, tanpa server MySQL/PostgreSQL atau konfigurasi password |
| Storage | Folder lokal yang dapat ditulis untuk primary, snapshot dan replica; dibuat otomatis |
| Port | 127.0.0.1:5000 coordinator dan 5001–5003 worker; 8501 untuk dashboard demo opsional |
| Terminal | Empat untuk coordinator/worker, satu untuk command client |
| Dataset | Dibuat melalui GENERATE_DATA: 500 mahasiswa sintetis, lima mata kuliah, 2.500 nilai |

Database runtime dan `.venv` tidak disimpan di GitHub. Fresh clone tidak membawa
dataset siap pakai. Storage default `storage/` relatif terhadap root repo;
`DPSDPS_STORAGE` dapat mengganti root storage bila diset pada terminal terkait.

## How to run — backend sequential dan distributed

Alur yang sudah berjalan saat ini adalah **terminal/client TCP**. Dashboard belum
menjadi pengendali backend; gunakan urutan berikut untuk demo backend lengkap.

### 1. Setup environment dan database metadata (sekali)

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

`scripts.setup` yang tersedia sekarang hanya membuat folder storage dan database
metadata. Tabel akademik dibuat ketika coordinator menginisialisasi DataService;
dataset beserta snapshot dibuat pada langkah 4. Bila `python` tidak ditemukan di
macOS, gunakan `python3` atau aktifkan `.venv` terlebih dahulu.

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

## Menjalankan multiprocessing dan benchmark yang tersedia

Engine multiprocessing sudah tersedia sebagai library dan diuji pool 2/4/8:

```bash
python -m unittest tests.test_parallel tests.test_metrics -v
```

Engine ini **belum didaftarkan pada coordinator TCP** karena adapter
`parallel/parallel_service.py` masih TODO. Jangan memakai SUBMIT_JOB dengan
mode multiprocessing/benchmark atau `scripts.run_benchmark` sebagai command final.
Rakha/Seli perlu menyelesaikan adapter dan benchmark CLI untuk menghubungkannya.
CSV hasil benchmark yang sudah ada: `benchmark_results/raw_benchmark.csv`.

## Menjalankan dashboard demo (opsional, terpisah dari backend)

Dependensi dashboard belum dipin di requirements; pasang pada virtualenv:

```bash
python -m pip install streamlit pandas numpy plotly
python -m streamlit run dashboard/app.py
```

Buka `http://localhost:8501`. Dashboard yang ada masih memakai data demo/CSV;
menjalankannya tidak otomatis menjalankan processing/sync pada coordinator.
Integrasi TCP, rules A–E dan format benchmark perlu diselesaikan Manda bersama
provider service. Tidak ada klaim dashboard sudah lolos pengujian end-to-end.

## Pengujian dan troubleshooting

```bash
# Semua test backend yang tersedia
python -m unittest discover -s tests -v
# Atau setelah pytest terpasang
python -m pytest -q

# Gate Nisrina: protocol, transfer, cluster dan empat OS process
python -m unittest tests.test_socket tests.test_replication tests.test_cluster tests.test_cluster_processes -v
```

Pemeriksaan terakhir: **59 tests lulus** pada Python 3.14; termasuk coordinator +
tiga worker sebagai OS process, corrupted transfer, timeout/reassignment,
dedup/stale attempt, peer, reconnect dan restart. Test memakai temporary database
dan port dinamis; tidak memerlukan cluster manual yang sedang hidup.

| Masalah | Yang diperiksa |
|---|---|
| `python: command not found` | Aktifkan virtualenv; di macOS gunakan python3 untuk membuatnya |
| `No module named tests/...` | Jalankan dari root repo, bukan dari dalam folder tests |
| `Connection refused` saat worker/client | Coordinator sudah hidup dan alamat/port cocok |
| `Address already in use` | Hentikan proses lama atau pilih port lain; jangan menjalankan dua coordinator untuk storage sama |
| `versions` kosong / indeks versi tidak ada | Generate dataset dan tunggu SUCCEEDED sebelum sync/process |
| `NODE_OFFLINE` / job FAILED | Cek status worker, replica version, rules dan error pada GET_JOB |
| Mode multiprocessing belum terintegrasi | Gunakan engine/test library; adapter coordinator masih pekerjaan Rakha/Seli |

Bila port 5000 terpakai, coordinator dapat dijalankan dengan `--port 5100`.
Worker harus memakai `--coordinator-port 5100`, dan client memakai
`Client(port=5100)`. `--host`, `--storage`, dan alamat coordinator worker tersedia
melalui `--help` pada module executable masing-masing.

## Sisa persiapan untuk aplikasi terpadu (dashboard → seluruh service)

Backend sequential/distributed sudah dapat dicoba dengan urutan di atas.
Untuk menjalankan seluruh project dari dashboard, masih perlu:

| Pemilik | Persiapan berikutnya |
|---|---|
| Seli + Rakha | Adapter multiprocessing/benchmark ke coordinator, validasi options dan metadata eksperimen |
| Seli | Lengkapi `scripts.run_cluster` dan `scripts.run_benchmark`; keduanya masih placeholder |
| Manda | Client TCP dashboard, submit/poll job tanpa duplikasi, rules core A–E, sumber benchmark aktual dan dependency pinning |
| Gina + Seli | Tuntaskan [review R1–R3](docs/SCHEMA_REPOSITORY_REVIEW.md): ID mutasi strict, orphan snapshot, koordinasi publisher |
| Semua | Fresh setup target Python 3.12, integration UI, screenshot/video aktual, laporan dan pengesahan rules |

Pekerjaan tersebut dicatat pada [TODOS.md](TODOS.md) dan belum dilanjutkan di
luar scope Nisrina. Arsitektur utama tidak perlu dirombak.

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
akan dihubungkan melalui client; penulisan primary tetap melalui single writer.
