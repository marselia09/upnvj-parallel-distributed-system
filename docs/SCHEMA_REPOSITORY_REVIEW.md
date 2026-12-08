# Review schema dan repository

**Update integrasi:** R1–R3 di bawah adalah temuan historis dan sudah ditangani.
Regression tests `test_review_r1_strict_mutation_ids`,
`test_review_r2_orphan_does_not_block_publish`, dan
`test_review_r3_concurrent_publishers` ada di tests/test_data.py. ID mutasi strict;
orphan final dipertahankan dan nomornya dilewati; lock publish dibagi per primary
dalam proses coordinator dengan temp unik. Tetap gunakan satu coordinator per storage.

Review terhadap implementasi pada commit `17c6b6d` (branch `Seli`), dengan
perubahan dokumentasi lokal tetap dipertahankan. Scope: schema akademik/metadata,
DataService, seed helpers, SnapshotRepository, SingleWriter dan tests terkait.
Review dilakukan langsung, tanpa reviewer terpisah. Tidak ada perbaikan kode
implementasi dalam review ini.

## Kesimpulan

Schema akademik dan repository sudah sesuai fondasi kontrak: FK, UNIQUE pasangan,
CHECK range, WAL/busy_timeout, single writer, immutable/versioned reads dan
sum/count processing dapat diintegrasikan. **Review selesai, tetapi masih ada
tiga temuan pada waktu review**; status penyelesaiannya ada pada update di atas.

## Temuan

### R1 — Tinggi: ID mutasi tidak divalidasi strict

Lokasi: `data_management/data_service.py:154–187` (`update_grade`, `delete_grade`,
`delete_student`). `nilai` diperiksa strict, tetapi student_id langsung dikirim
ke SQLite. Python bool dikonversi ke 1/0 oleh sqlite3.

Reproduksi pada fixture:

1. Insert `tests.fixtures.academic_fixture()`.
2. `update_grade(True, 'A', 12)` berhasil mengubah nilai mahasiswa ID 1 menjadi 12.
3. `delete_student(True)` berhasil menghapus mahasiswa ID 1 beserta nilai-nilainya;
   mahasiswa tersisa hanya ID 2.

Dampak: request dengan tipe ID salah dapat menargetkan mahasiswa lain. Ini
bertentangan dengan validasi strict pada kontrak, dan perlu ditangani sebelum
payload JSON client diteruskan ke data service.

Tindak lanjut Gina: validasi `type(student_id) is int` dan `student_id > 0` pada
semua mutasi; validasi kode matkul sebagai string nonkosong/trimmed. Tulis test
True/False/string/float/ID nonpositif dengan assertion data sebelum=sesudah.
Seli memastikan dispatch tidak melewati validasi service.

### R2 — Tinggi: orphan snapshot memblokir publish setelah crash

Lokasi: `data_management/data_service.py:216–239`. Versi dipilih dari
`MAX(dataset_versions)+1`, tetapi file final dipublish sebelum metadata didaftarkan.
Crash setelah rename dan sebelum register meninggalkan `dataset_vN.db` yang tidak
terdaftar. Publish selanjutnya memilih versi N lagi, lalu selalu FileExistsError.

Reproduksi: buat snapshot valid `dataset_v1.db` lewat `_build_snapshot` tanpa
registrasi (mensimulasikan sisa file setelah crash); panggil `publish_snapshot`.
Hasil: FileExistsError dan `dataset_versions` tetap kosong.

Dampak: restart coordinator belum memulihkan kemampuan publish dataset sampai
ada intervensi pada file/metadata. Recovery job pada core tidak menyelesaikan ini.

Tindak lanjut Gina+Seli: tetapkan recovery orphan pada startup/publish, misalnya
validasi dan rekonsiliasi atau karantina snapshot yang belum terdaftar, kemudian
alokasikan versi aman. Jangan menimpa/menghapus snapshot yang direferensikan job.
Test crash boundary rename→register lalu restart→publish harus berhasil, dengan
versi terdaftar lama dan checksumnya tetap utuh.

### R3 — Sedang: lock publish hanya per instance dan temp path dibagi

Lokasi: `data_management/data_service.py:115,210–225`. Dua DataService untuk
primary/storage sama mempunyai lock berbeda, menghitung versi sama dan memakai
`dataset_vN.db.tmp` yang sama. Operasi `temp.unlink` dapat menghapus file milik
publish lain sebelum proses tersebut menghitung hash atau melakukan rename.

Reproduksi terarah: dua instance berbagi writer/storage; tahan publisher pertama
setelah `_build_snapshot`, lalu jalankan publisher kedua dan lanjutkan pertama.
Publisher kedua berhasil; pertama gagal FileNotFoundError pada file `.tmp`.
Satu versi terdaftar. Koneksi SQLite single writer tidak mengunci operasi file ini.

Tindak lanjut Gina+Seli: pilih dan dokumentasikan satu publisher per storage yang
benar-benar ditegakkan saat wiring, atau gunakan koordinasi publish lintas
instance, temp name unik dan reservasi versi/no-clobber final publish. Temp unik
saja belum menyelesaikan perebutan versi/final path. Test dua publish concurrent
harus memberi versi unik atau penolakan terkontrol tanpa merusak file pihak lain.

## Bagian yang sudah diverifikasi

- `schema.sql`: normalisasi students/courses/grades, FK, UNIQUE NIM/kode/pair,
  CHECK nilai/SKS dan view dengan student_id sesuai DTO.
- `insert_academic`: identity conflict ditolak; tidak commit di dalam callback;
  batch gagal di-rollback oleh writer.
- `DataService`: kelengkapan 500×5 diperiksa sebelum publish utama; validator core
  tetap dapat digunakan untuk fixture kecil.
- Snapshot hanya memuat tabel akademik dan manifest, bukan metadata operasional;
  integrity/FK/count diperiksa saat build, checksum dihitung sebelum register.
- Pembacaan memakai SQLite `mode=ro` dari path versi, bukan primary live;
  filter mahasiswa deduplicated/chunked dan output terurut ID record.
- Schema metadata memenuhi kolom minimum kontrak. `core/repository.py` adalah
  Protocol; implementasi struktural `load_records` tersedia pada DataService.

## Bukti pengujian

```bash
python3 -m unittest tests.test_data tests.test_integration -v
```

Hasil: **23 tests lulus**. Reproduksi R1–R3 dijalankan terpisah dengan temporary
storage; tidak mengubah database runtime atau menambah failing tests ke suite.
Tests yang sudah ada belum menutup R1–R3. Tambahkan regression tests saat perbaikan.

Review ini bukan sign-off TCP/replikasi antarnode atau benchmark, yang berada
di luar scope schema/repository.
