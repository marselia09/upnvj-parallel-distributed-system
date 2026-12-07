"""Generator dataset akademik SINTETIS (kontrak v1, docs/INTEGRATION.md).

generate_dataset(record_count, seed) -> list[GradeRecord]
- Jumlah record tepat record_count; seed sama -> isi sama.
- Setiap mahasiswa mendapat lima mata kuliah (katalog di seed.py); mahasiswa
  terakhir boleh kurang dari lima bila record_count bukan kelipatan 5 (untuk
  unit test kecil). record_count=2500 -> tepat 500 mahasiswa x 5 mata kuliah.
- Pasangan (student_id, kode_mk) unik; NIM unik; mahasiswa dikelompokkan per prodi.
"""
import random

from core.models import GradeRecord
from data_management.seed import (
    ANGKATAN,
    MATA_KULIAH,
    NAMA_BELAKANG,
    NAMA_DEPAN,
    PROGRAM_STUDI,
)

# Tingkat kesulitan simulasi per mata kuliah (offset terhadap rata-rata 70).
KESULITAN = {"SIM101": 1.0, "SIM102": 3.0, "SIM103": -3.0, "SIM104": 0.0, "SIM105": -2.0}
MAX_NIM_URUT = 9999


def _cek_int(value, name, minimum=None):
    # type() agar bool (subclass int) ikut ditolak.
    if type(value) is not int:
        raise ValueError(f"{name} harus bilangan bulat, bukan {type(value).__name__}")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} tidak boleh kurang dari {minimum}")


def _alokasi(total, bobot):
    """Pembagian metode sisa terbesar (aritmetika integer, deterministik)."""
    jumlah_bobot = sum(bobot)
    hasil = [total * b // jumlah_bobot for b in bobot]
    sisa = [total * b % jumlah_bobot for b in bobot]
    urutan = sorted(range(len(bobot)), key=lambda i: (-sisa[i], i))
    for i in urutan[: total - sum(hasil)]:
        hasil[i] += 1
    return hasil


def _nilai(rng, rata_rata):
    return round(min(100.0, max(0.0, rng.gauss(rata_rata, 10))), 2)


def generate_dataset(record_count, seed):
    _cek_int(record_count, "record_count", 0)
    _cek_int(seed, "seed")
    if record_count == 0:
        return []

    rng = random.Random(seed)
    per_mahasiswa = len(MATA_KULIAH)
    jumlah_mahasiswa = -(-record_count // per_mahasiswa)  # pembulatan ke atas
    alokasi = _alokasi(jumlah_mahasiswa, [p.bobot for p in PROGRAM_STUDI])

    records = []
    student_id = 0
    for prodi, jumlah in zip(PROGRAM_STUDI, alokasi):
        urut = {}
        for _ in range(jumlah):
            student_id += 1
            angkatan = rng.choice(ANGKATAN)
            urut[angkatan] = urut.get(angkatan, 0) + 1
            if urut[angkatan] > MAX_NIM_URUT:
                raise ValueError("record_count terlalu besar untuk format NIM sintetis")
            # NIM sintetis 8 digit: [angkatan 2 digit][prodi 2 digit][urut 4 digit]
            nim = f"{angkatan % 100:02d}{prodi.kode:02d}{urut[angkatan]:04d}"
            nama = f"{rng.choice(NAMA_DEPAN)} {rng.choice(NAMA_BELAKANG)}"
            kemampuan = rng.gauss(0, 8)
            for mk in MATA_KULIAH:
                if len(records) == record_count:
                    break
                records.append(
                    GradeRecord(
                        no=len(records) + 1,
                        student_id=student_id,
                        nama=nama,
                        nim=nim,
                        program_studi=prodi.nama,
                        kode_mk=mk.kode,
                        nama_mk=mk.nama,
                        sks=mk.sks,
                        nilai=_nilai(rng, 70 + kemampuan + KESULITAN[mk.kode]),
                    )
                )
    return records
