# Panduan gate pengujian anggota

## Status integrasi terbaru

Update origin/main `fc303dd` sudah digabungkan dengan integrasi lokal. Client TCP
baru memiliki request validation, error mapping tanpa prefix ganda, polling deadline
dan validasi pagination; API tersebut diuji melawan coordinator pada
tests/test_end_to_end.py dan unit cases tests/test_client.py. Seluruh suite terakhir
berjumlah 101 tests. Perubahan dari stash tetap dipertahankan.

Seluruh gate implementasi tersedia dan dijalankan dengan `python -m pytest -q`.
Tabel status scaffold di bawah adalah referensi pembagian gate awal; generator,
parallel, socket, replication dan integrasi live sekarang telah diimplementasikan.
Gate tambahan:

```bash
python -m pytest tests/test_end_to_end.py tests/test_dashboard.py tests/test_scripts.py -q
```

Mencakup tiga mode pada dataset 2.500, persisted options, benchmark server dan
distributed terpisah, edit ketika job aktif, startup/shutdown launcher, UI backend
empat OS process, submit tanpa duplikasi saat rerun dan error koneksi tanpa demo
fallback. AppTest memulihkan `sys.modules['__main__']` agar tidak mencemari test
multiprocessing spawn setelahnya. Pengujian browser manual/screenshot/video dan
fresh setup target Python 3.12 pada perangkat lain tetap menjadi gate release.

Jalankan dari root repository. Test memakai unittest dan juga dapat dikoleksi pytest.
Tidak membutuhkan database produksi: foundation memakai temporary directory.

## Command dan interpretasi

| Gate | Command | Kondisi sekarang |
|---|---|---|
| Foundation Seli | `python -m unittest tests.test_integration tests.test_processing -v` | Harus lulus |
| Generator Gina | `python -m unittest tests.test_data -v` | Merah sampai generator dibuat |
| Engine Rakha | `python -m unittest tests.test_parallel -v` | Merah sampai engine dibuat |
| Framing Nisrina | `python -m unittest tests.test_socket -v` | Merah sampai protocol dibuat |
| Semua automated gates | `python -m unittest discover -s tests -v` | Belum lulus karena modul masih scaffold |
| Alternatif pytest | `python -m pytest -q` | Sama: seluruh gate, termasuk yang belum dibuat |

- `OK`/passed: assertions gate tersebut terpenuhi, bukan seluruh fitur sudah selesai.
- `FAIL ... TODO Gina/Rakha/Nisrina ...`: fungsi kontrak belum tersedia; implementasikan fungsi
  tersebut, jangan menghapus assertion/skip test agar terlihat hijau.
- `FAIL` nilai aktual berbeda: bandingkan fixture/kontrak; perbaiki implementasi.
- `ERROR`: lihat traceback import/runtime/timeout; bukan bukti fitur benar.
- Test dengan docstring saja bukan pengujian. `test_replication.py` masih slot kerja.

CI wajib menjalankan foundation. Acceptance per modul dijalankan pada workflow
manual GitHub Actions `module-acceptance` sehingga scaffold tidak terlihat sebagai
fitur lulus dan foundation dapat tetap direview terpisah.

## Oracle fixture manual

Fixture di bawah adalah unit-test kecil, bukan dataset utama demo/benchmark.
Dataset utama wajib 500 mahasiswa sintetis, 5 mata kuliah, 2.500 nilai. Test
`test_main_dataset_has_500_students_and_five_courses_each` memeriksa jumlah
student_id/NIM unik, katalog lima mata kuliah dan kelengkapan per mahasiswa.
Pengelompokan memakai program studi; validasi semantik tetap melalui core validator.
Referensi konteks publik UPNVJ tidak berarti data mahasiswa aktual diproses.

`tests/fixtures.py` berisi tiga record:

| Mahasiswa | Nilai/SKS | Rata-rata | IPK | Lulus |
|---|---|---|---|---|
| Ana / 001 | 90/3, 70/2 | 80 | (4×3 + 2×2)/5 = 3.2 | 2 |
| Budi / 002 | 85/3 | 85 | 4 | 1 |

Ranking student IDs `[2, 1]`; histogram A=2, C=1, B/D/E=0.
Course A sum=175/count=2; course B sum=70/count=1; program TI sum=245/count=3.
Statistik mean = sum/count, jangan rata-ratakan mean partisi.
Float antar-engine toleransi absolut `1e-9`; tidak membulatkan sebelum agregasi.

## Gate integrasi yang WAJIB ditambahkan pemilik modul

Berikut spesifikasi test, **belum automated**. Gunakan temporary storage, port
dinamis dan timeout terbatas. Tulis assertion hasil, bukan hanya script print.

| TC | Owner / file test | Arrange → Act → assertion wajib |
|---|---|---|
| 02 | Gina / test_data | Batch satu valid + satu invalid (-1/101/NaN/SKS0/nama kosong) → insert → exception/validation invalid, count sebelum=sesudah |
| 03 | Gina / test_data | Insert NIM/pair duplikat atau FK invalid → IntegrityError, transaksi rollback |
| 06 | Rakha / test_parallel | Utama 2.500 nilai, 5 raw runs/config; raw times known → median, speedup=seq/pool, throughput=count/time, efficiency=speedup/workers×100 |
| 07 | Nisrina / test_socket | Start coordinator+3 workers → register → tepat 3 node aktif; request IDs ter-echo |
| 08 | Nisrina+Seli / test_integration | Fixture dipartisi 3 mahasiswa atau lebih → distributed → tiap node sehat mendapat task; output setara sequential |
| 09 | Nisrina / test_socket | Worker A meminta status langsung ke B → node_id/status/version/checksum B diterima |
| 10 | Gina+Nisrina / test_replication | Publish versi baru → sync 3 workers → seluruh ACK, hash/record_count/manifest cocok |
| 11 | Nisrina / test_replication | Ubah satu byte chunk → end transfer → ditolak; replica versi lama/hash tetap valid |
| 12 | Nisrina / test_replication | Task meminta versi tidak tersedia → VERSION_MISMATCH; tidak ada processing sebelum sync |
| 13 | Nisrina / test_integration | Hentikan worker saat task berjalan → offline terdeteksi ≤ timeout+toleransi; reassign atau FAILED jelas, tidak hang |
| 14 | Nisrina+Seli / test_integration | Kirim task result dua kali dan attempt lama → ACK idempotent/ignore stale, count akhir tidak bertambah |
| 15 | Manda / test_dashboard (buat) | Mock client + klik submit + 3 rerun → submit call count=1, polling bertambah, job_id tetap |
| 16 | Manda+semua / manual | Fresh clone/venv/setup/demo sesuai README → command berhasil, screenshot/video output aktual |
| 18 | Nisrina / test_socket | Kirim frame invalid ke server nyata lalu request valid → error aman dan server masih melayani |
| 19 | Gina+Seli / test_integration | Submit job versi 1, ubah primary/publish versi 2 saat job aktif → hasil job tetap fixture versi 1 |
| 20 | Seli+Nisrina / test_integration | Restart coordinator dengan RUNNING job → FAILED/interrupted dan tidak ada hasil parsial |

TC04 dan sebagian TC20 ada di foundation; TC01/05/framing TC18 sudah disiapkan
sebagai executable gates. Test yang tersedia tidak membuktikan transport sebenarnya
memakai multiprocessing spawn atau real TCP: reviewer harus memeriksa implementasi
dan menjalankan gate proses/cluster aktual juga.

## Browser checklist Manda

Demo utama memakai 500 mahasiswa/2.500 nilai dan tiga worker. Eksperimen
5.000/10.000/50.000/100.000 nilai diberi label opsional; tidak mengganti bukti utama.
Laporan benchmark harus tetap memuat hasil utama meskipun multiprocessing lambat.

- Submit sekali, refresh/pindah page: job tidak terduplikasi.
- Saat backend mati: pesan error terlihat, UI tidak hang atau menampilkan sukses palsu.
- Result kosong dan pagination akhir ditampilkan dengan benar.
- Versi/mode/job ID di layar cocok response client; statistik bukan hardcoded.
- Simpan screenshot dan catat command/commit/version/job ID pada laporan test PR.
