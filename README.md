# Student Processing System — DPSDPS

Dataset utama: **500 mahasiswa sintetis × 5 mata kuliah = 2.500 nilai**,
referensi konteks publik UPNVJ, pengelompokan program studi, SQLite dan tiga
worker node. Mode sequential, multiprocessing dan distributed. Benchmark
5.000/10.000/50.000/100.000 nilai bersifat opsional untuk skalabilitas.

Foundation Seli tersedia pada branch `main`.
Rancangan lengkap: [PLAN](docs/PLAN.md), [arsitektur](docs/ARCHITECTURE.md),
[kontrak](docs/INTEGRATION.md), [handoff implementasi](docs/IMPLEMENTATION.md).

Mulai pengerjaan anggota dari [TODOS.md](TODOS.md); command, oracle, dan gate
acceptance tersedia di [panduan test](docs/testing.md).

## Setup

Target Python 3.12. Core hanya menggunakan standard library.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m scripts.setup
python -m pytest tests/test_integration.py tests/test_processing.py -q
```

Windows: gunakan `.venv\Scripts\Activate.ps1` untuk aktivasi.
Alternatif tanpa dependency: `python -m unittest tests.test_integration tests.test_processing -v`.
Seluruh gate: `python -m unittest discover -s tests -v` — acceptance modul scaffold
akan gagal sampai implementasi pemilik modul selesai; ini bukan suite foundation.
Storage default relatif terhadap root repo; override dengan `DPSDPS_STORAGE`.
Database runtime tidak disimpan di Git.

## Ownership

| Anggota | Modul |
|---|---|
| Seli | config, core, application dispatch/persistence, scripts, integration tests |
| Gina | data_management, academic schema/snapshot dan implementasi repository |
| Rakha | parallel, benchmark dan metrics |
| Nisrina | distributed TCP, scheduler, heartbeat, replication |
| Manda | dashboard dan dokumentasi demo |

File modul Gina, Rakha, Nisrina, dan Manda adalah scaffold terdokumentasi, bukan implementasi selesai.
Coordinator application di `core/application.py`; transport nantinya di
`distributed/coordinator.py`. Jangan menaruh koneksi SQLite di worker atau dashboard.
Network cluster, benchmark CLI dan UI menunggu implementasi pemilik modul.
