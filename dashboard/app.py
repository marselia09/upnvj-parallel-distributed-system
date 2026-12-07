
import streamlit as st
import pandas as pd
import numpy as np
from pathlib import Path

from charts import (
    grade_distribution_chart,
    average_by_course_chart,
    average_by_program_chart,
    score_distribution_chart,
    benchmark_time_chart,
    benchmark_speedup_chart
)

from components import (
    show_status,
    show_node_status,
    show_error,
    show_empty_state,
    paginate_dataframe
)


# ==================================================
# 1. KONFIGURASI
# ==================================================

st.set_page_config(
    page_title="Dashboard Akademik FIK UPNVJ",
    page_icon="🎓",
    layout="wide"
)

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT.parent / "data_management"

st.title("Dashboard Pengolahan Nilai Mahasiswa")
st.caption(
    "Fakultas Ilmu Komputer | "
    "Universitas Pembangunan Nasional Veteran Jakarta"
)

st.divider()


# ==================================================
# 2. FUNGSI BANTU
# ==================================================

def calculate_grade(score):
    if pd.isna(score):
        return "Belum ada"
    elif score >= 85:
        return "A"
    elif score >= 80:
        return "A-"
    elif score >= 75:
        return "B+"
    elif score >= 70:
        return "B"
    elif score >= 65:
        return "B-"
    elif score >= 60:
        return "C"
    return "D"


def validate_dataframe(df, required_columns, name):
    missing = [
        column for column in required_columns
        if column not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Kolom {missing} tidak ditemukan pada {name}."
        )


# ==================================================
# 3. DATA SIMULASI SEMENTARA
# ==================================================

@st.cache_data
def create_demo_data():

    rng = np.random.default_rng(42)

    prodi = (
        ["D3 Sistem Informasi"] * 161
        + ["S1 Informatika"] * 295
        + ["S1 Sistem Informasi"] * 32
        + ["S1 Sains Data"] * 12
    )

    students = pd.DataFrame({
        "student_id": [
            f"MHS{i:04d}" for i in range(1, 501)
        ],
        "program_studi": prodi,
        "angkatan": rng.choice(
            [2022, 2023, 2024, 2025],
            size=500
        )
    })

    courses = [
        "Algoritma dan Pemrograman",
        "Basis Data",
        "Sistem Operasi",
        "Jaringan Komputer",
        "Komputasi Paralel"
    ]

    records = []

    for _, student in students.iterrows():

        for course in courses:

            tugas, uts, uas = rng.uniform(50, 100, 3)

            final_score = (
                0.30 * tugas
                + 0.30 * uts
                + 0.40 * uas
            )

            records.append({
                "student_id": student["student_id"],
                "program_studi": student["program_studi"],
                "mata_kuliah": course,
                "tugas": round(tugas, 2),
                "uts": round(uts, 2),
                "uas": round(uas, 2),
                "nilai_akhir": round(final_score, 2),
                "grade": calculate_grade(final_score)
            })

    return students, pd.DataFrame(records)


# ==================================================
# 4. MEMBACA DATASET
# ==================================================

students, grades = create_demo_data()

student_file = DATA_DIR / "mahasiswa.csv"
grade_file = DATA_DIR / "nilai.csv"

data_source = "Data sintetis sementara"

try:

    if student_file.exists():
        students = pd.read_csv(student_file)

    if grade_file.exists():
        grades = pd.read_csv(grade_file)

    validate_dataframe(
        students,
        ["student_id", "program_studi"],
        "mahasiswa.csv"
    )

    validate_dataframe(
        grades,
        ["mata_kuliah"],
        "nilai.csv"
    )

    if "nilai_akhir" not in grades.columns:

        validate_dataframe(
            grades,
            ["tugas", "uts", "uas"],
            "nilai.csv"
        )

        grades["nilai_akhir"] = (
            0.30 * grades["tugas"]
            + 0.30 * grades["uts"]
            + 0.40 * grades["uas"]
        )

    if "program_studi" not in grades.columns:

        if "student_id" in grades.columns:
            grades = grades.merge(
                students[["student_id", "program_studi"]],
                on="student_id",
                how="left"
            )
        else:
            raise ValueError(
                "Kolom program_studi atau student_id "
                "tidak tersedia pada data nilai."
            )

    if "grade" not in grades.columns:
        grades["grade"] = grades["nilai_akhir"].apply(
            calculate_grade
        )

    if student_file.exists() or grade_file.exists():
        data_source = "Data eksternal tersedia"

except Exception as error:

    st.error(
        f"Gagal membaca dataset eksternal: {error}"
    )
    st.warning(
        "Dashboard sementara menggunakan data sintetis."
    )

    students, grades = create_demo_data()
    data_source = "Data sintetis sementara"


# ==================================================
# 5. SIDEBAR NAVIGATION
# ==================================================

st.sidebar.title("🎓 FIK UPNVJ")

st.sidebar.caption(
    "Sistem Pengolahan Nilai Mahasiswa"
)

page = st.sidebar.radio(
    "MENU UTAMA",
    [
        "Overview",
        "Data Mahasiswa",
        "Data Nilai",
        "Statistik Akademik",
        "Benchmark",
        "Distributed System"
    ]
)

st.sidebar.divider()

st.sidebar.caption(
    f"Sumber: {data_source}"
)

st.sidebar.caption(
    "Project UAS Kelompok 6"
)


# ==================================================
# 6. OVERVIEW
# ==================================================

if page == "Overview":

    st.header("Ringkasan Akademik")

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Total Mahasiswa",
        f"{len(students):,}"
    )

    col2.metric(
        "Rekaman Nilai",
        f"{len(grades):,}"
    )

    col3.metric(
        "Program Studi",
        students["program_studi"].nunique()
    )

    col4.metric(
        "Mata Kuliah",
        grades["mata_kuliah"].nunique()
    )

    st.caption(f"Sumber data: {data_source}")

    st.divider()

    left, right = st.columns(2)

    with left:

        st.subheader(
            "Mahasiswa per Program Studi"
        )

        counts = students[
            "program_studi"
        ].value_counts().reset_index()

        counts.columns = [
            "program_studi",
            "jumlah"
        ]

        import plotly.express as px

        fig = px.bar(
            counts,
            x="program_studi",
            y="jumlah",
            labels={
                "program_studi": "Program Studi",
                "jumlah": "Jumlah Mahasiswa"
            }
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

    with right:

        st.subheader(
            "Distribusi Predikat Nilai"
        )

        fig = grade_distribution_chart(grades)

        st.plotly_chart(
            fig,
            use_container_width=True
        )

    st.subheader(
        "Rata-rata Nilai per Mata Kuliah"
    )

    fig = average_by_course_chart(grades)

    st.plotly_chart(
        fig,
        use_container_width=True
    )


# ==================================================
# 7. DATA MAHASISWA
# ==================================================

elif page == "Data Mahasiswa":

    st.header("Data Mahasiswa")

    keyword = st.text_input(
        "Cari ID Mahasiswa",
        placeholder="Masukkan ID mahasiswa"
    )

    filtered = students.copy()

    if keyword:
        filtered = filtered[
            filtered["student_id"]
            .astype(str)
            .str.contains(
                keyword,
                case=False,
                na=False
            )
        ]

    st.metric(
        "Jumlah Mahasiswa",
        len(filtered)
    )

    if filtered.empty:
        show_empty_state(
            "Mahasiswa tidak ditemukan."
        )
    else:
        paginate_dataframe(
            filtered,
            page_size=10,
            key="mahasiswa"
        )


# ==================================================
# 8. DATA NILAI
# ==================================================

elif page == "Data Nilai":

    st.header("Data Nilai Mahasiswa")

    courses = sorted(
        grades["mata_kuliah"]
        .dropna()
        .unique()
        .tolist()
    )

    selected = st.selectbox(
        "Pilih Mata Kuliah",
        ["Semua"] + courses
    )

    filtered = grades.copy()

    if selected != "Semua":
        filtered = filtered[
            filtered["mata_kuliah"] == selected
        ]

    if filtered.empty:

        show_empty_state(
            "Belum ada data nilai."
        )

    else:

        col1, col2 = st.columns(2)

        col1.metric(
            "Total Rekaman",
            len(filtered)
        )

        col2.metric(
            "Rata-rata Nilai",
            f"{filtered['nilai_akhir'].mean():.2f}"
        )

        paginate_dataframe(
            filtered,
            page_size=10,
            key="nilai"
        )

        st.download_button(
            "Download Data Nilai CSV",
            filtered.to_csv(
                index=False
            ).encode("utf-8"),
            file_name="data_nilai_upnvj.csv",
            mime="text/csv"
        )


# ==================================================
# 9. STATISTIK AKADEMIK
# ==================================================

elif page == "Statistik Akademik":

    st.header("Statistik Akademik")

    st.subheader(
        "Rata-rata Nilai per Program Studi"
    )

    fig = average_by_program_chart(grades)

    st.plotly_chart(
        fig,
        use_container_width=True
    )

    st.subheader(
        "Distribusi Nilai Akhir"
    )

    fig = score_distribution_chart(grades)

    st.plotly_chart(
        fig,
        use_container_width=True
    )

    st.subheader(
        "Distribusi Predikat"
    )

    fig = grade_distribution_chart(grades)

    st.plotly_chart(
        fig,
        use_container_width=True
    )


# ==================================================
# 10. BENCHMARK
# ==================================================

elif page == "Benchmark":

    st.header(
        "Analisis Kinerja Komputasi"
    )

    benchmark_file = ROOT / "benchmark.csv"

    if benchmark_file.exists():

        try:

            benchmark = pd.read_csv(
                benchmark_file
            )

            st.subheader(
                "Data Hasil Benchmark"
            )

            st.dataframe(
                benchmark,
                use_container_width=True,
                hide_index=True
            )

            if {
                "metode",
                "execution_time"
            }.issubset(benchmark.columns):

                st.subheader(
                    "Perbandingan Execution Time"
                )

                fig = benchmark_time_chart(
                    benchmark
                )

                st.plotly_chart(
                    fig,
                    use_container_width=True
                )

            if {
                "metode",
                "speedup"
            }.issubset(benchmark.columns):

                st.subheader(
                    "Perbandingan Speedup"
                )

                fig = benchmark_speedup_chart(
                    benchmark
                )

                st.plotly_chart(
                    fig,
                    use_container_width=True
                )

            if "throughput" in benchmark.columns:

                st.subheader(
                    "Throughput"
                )

                fig = px.bar(
                    benchmark,
                    x="metode",
                    y="throughput",
                    title="Perbandingan Throughput"
                )

                st.plotly_chart(
                    fig,
                    use_container_width=True
                )

            show_status(
                "Data benchmark berhasil dibaca.",
                "success"
            )

        except Exception as error:

            show_error(
                "Gagal menampilkan hasil benchmark.",
                str(error)
            )

    else:

        show_empty_state(
            "Hasil benchmark belum tersedia. "
            "Menunggu file benchmark.csv dari anggota "
            "yang mengerjakan komputasi paralel."
        )


# ==================================================
# 11. DISTRIBUTED SYSTEM
# ==================================================

elif page == "Distributed System":

    st.header(
        "Monitoring Distributed System"
    )

    node_file = ROOT / "node_status.csv"

    if node_file.exists():

        try:

            nodes = pd.read_csv(node_file)

            st.subheader(
                "Status Worker Node"
            )

            required = [
                "node",
                "status"
            ]

            validate_dataframe(
                nodes,
                required,
                "node_status.csv"
            )

            columns = st.columns(3)

            for i, (_, node) in enumerate(
                nodes.iterrows()
            ):

                with columns[i % 3]:

                    show_node_status(
                        str(node["node"]),
                        str(node["status"])
                    )

                    if "total_data" in nodes.columns:
                        st.caption(
                            f"Data diproses: "
                            f"{node['total_data']}"
                        )

            st.subheader(
                "Detail Node"
            )

            st.dataframe(
                nodes,
                use_container_width=True,
                hide_index=True
            )

        except Exception as error:

            show_error(
                "Gagal membaca status node.",
                str(error)
            )

    else:

        st.subheader(
            "Status Worker Node"
        )

        columns = st.columns(3)

        for i, col in enumerate(columns, 1):

            with col:
                st.metric(
                    f"Node {i}",
                    "Belum terhubung"
                )

        show_status(
            "Menunggu integrasi Socket Programming.",
            "warning"
        )

    st.divider()

    st.subheader(
        "Database Replication"
    )

    replication_file = ROOT / "replication_status.csv"

    if replication_file.exists():

        try:

            replication = pd.read_csv(
                replication_file
            )

            st.dataframe(
                replication,
                use_container_width=True,
                hide_index=True
            )

        except Exception as error:

            show_error(
                "Gagal membaca status replikasi.",
                str(error)
            )

    else:

        show_empty_state(
            "Status database replication belum tersedia. "
            "Menunggu integrasi modul distributed system."
        )


# ==================================================
# 12. FOOTER
# ==================================================

st.divider()

st.caption(
    "Project UAS Kelompok 6 | "
    "Fakultas Ilmu Komputer UPNVJ"
)

st.caption(
    "Data sintetis digunakan sebagai data demonstrasi, "
    "bukan data akademik asli UPNVJ."
)
