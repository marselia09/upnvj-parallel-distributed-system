# Student Processing System — DPSDPS

Foundation anggota 1 tersedia pada branch `feature/architecture`.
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
| 1 | config, core, application dispatch/persistence, scripts, integration tests |
| 2 | data_management, academic schema/snapshot dan implementasi repository |
| 3 | parallel, benchmark dan metrics |
| 4 | distributed TCP, scheduler, heartbeat, replication |
| 5 | dashboard dan dokumentasi demo |

File modul anggota 2–5 adalah scaffold terdokumentasi, bukan implementasi selesai.
Coordinator application di `core/application.py`; transport nantinya di
`distributed/coordinator.py`. Jangan menaruh koneksi SQLite di worker atau dashboard.
Network cluster, benchmark CLI dan UI menunggu implementasi pemilik modul.
