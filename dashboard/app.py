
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

    import plotly.express as px

    st.header("Analisis Kinerja Komputasi")

    benchmark_file = (
        ROOT.parent
        / "benchmark_results"
        / "raw_benchmark.csv"
    )

    if benchmark_file.exists():

        try:
            benchmark = pd.read_csv(benchmark_file)

            required_columns = {
                "mode",
                "workers",
                "repeat_no",
                "record_count",
                "elapsed_s"
            }

            if not required_columns.issubset(benchmark.columns):
                raise ValueError(
                    "Format kolom CSV benchmark tidak sesuai."
                )

            # Ringkasan berdasarkan metode dan jumlah worker
            summary = (
                benchmark
                .groupby(["mode", "workers"], as_index=False)
                .agg(
                    median_time=("elapsed_s", "median"),
                    average_time=("elapsed_s", "mean"),
                    min_time=("elapsed_s", "min"),
                    max_time=("elapsed_s", "max"),
                    total_runs=("repeat_no", "count"),
                    record_count=("record_count", "first")
                )
            )

            # Menghitung throughput
            summary["throughput"] = (
                summary["record_count"] / summary["median_time"]
            )

            # Mengambil median waktu sequential sebagai baseline
            sequential_rows = summary[
                summary["mode"] == "sequential"
            ]

            if sequential_rows.empty:
                raise ValueError(
                    "Data benchmark sequential tidak ditemukan."
                )

            sequential_time = sequential_rows.iloc[0]["median_time"]

            # Menghitung speedup dan efficiency
            summary["speedup"] = (
                sequential_time / summary["median_time"]
            )

            summary["efficiency"] = summary.apply(
    lambda row: (
        row["speedup"] / row["workers"] * 100
        if row["mode"] == "multiprocessing"
        else float("nan")
    ),
    axis=1
)

            # Nama metode untuk tampilan
            summary["metode"] = summary.apply(
                lambda row:
                    "Sequential"
                    if row["mode"] == "sequential"
                    else f"Multiprocessing ({int(row['workers'])} worker)",
                axis=1
            )

            # METRIK UTAMA
            st.subheader("Ringkasan Hasil Benchmark")

            sequential_result = summary[
                summary["mode"] == "sequential"
            ].iloc[0]

            fastest_result = summary.loc[
                summary["median_time"].idxmin()
            ]

            col1, col2, col3, col4 = st.columns(4)

            col1.metric(
                "Jumlah Pengujian",
                len(benchmark)
            )

            col2.metric(
                "Jumlah Data",
                f"{int(benchmark['record_count'].iloc[0]):,}"
            )

            col3.metric(
                "Median Sequential",
                f"{sequential_time:.5f} detik"
            )

            col4.metric(
                "Metode Tercepat",
                fastest_result["metode"]
            )

            st.caption(
                "Pengujian menggunakan data sintetis dengan "
                "5 kali pengulangan pada setiap konfigurasi."
            )

            st.divider()

            # TABEL DATA MENTAH
            st.subheader("Data Mentah Hasil Benchmark")

            st.dataframe(
                benchmark,
                use_container_width=True,
                hide_index=True
            )

            # TABEL RINGKASAN
            st.subheader("Ringkasan per Konfigurasi")

            display_summary = summary[
                [
                    "metode",
                    "total_runs",
                    "median_time",
                    "average_time",
                    "throughput",
                    "speedup",
                    "efficiency"
                ]
            ].copy()

            display_summary.columns = [
                "Metode",
                "Jumlah Pengujian",
                "Median (detik)",
                "Rata-rata (detik)",
                "Throughput (data/detik)",
                "Speedup",
                "Efisiensi (%)"
            ]

            st.dataframe(
                display_summary.round(4),
                use_container_width=True,
                hide_index=True
            )

            st.divider()

            # GRAFIK EXECUTION TIME
            st.subheader("Perbandingan Execution Time")

            fig_time = px.bar(
                summary,
                x="metode",
                y="median_time",
                color="mode",
                text="median_time",
                labels={
                    "metode": "Metode Pemrosesan",
                    "median_time": "Median Waktu (detik)",
                    "mode": "Jenis Pemrosesan"
                },
                title="Median Waktu Eksekusi"
            )

            st.plotly_chart(
                fig_time,
                use_container_width=True
            )

            # GRAFIK SPEEDUP
            st.subheader("Perbandingan Speedup")

            fig_speedup = px.bar(
                summary,
                x="metode",
                y="speedup",
                color="mode",
                text="speedup",
                labels={
                    "metode": "Metode Pemrosesan",
                    "speedup": "Speedup",
                    "mode": "Jenis Pemrosesan"
                },
                title="Speedup terhadap Sequential"
            )

            fig_speedup.add_hline(
                y=1,
                line_dash="dash",
                annotation_text="Baseline Sequential"
            )

            st.plotly_chart(
                fig_speedup,
                use_container_width=True
            )

            # GRAFIK THROUGHPUT
            st.subheader("Perbandingan Throughput")

            fig_throughput = px.bar(
                summary,
                x="metode",
                y="throughput",
                color="mode",
                text="throughput",
                labels={
                    "metode": "Metode Pemrosesan",
                    "throughput": "Data per Detik",
                    "mode": "Jenis Pemrosesan"
                },
                title="Throughput Pemrosesan"
            )

            st.plotly_chart(
                fig_throughput,
                use_container_width=True
            )

            # GRAFIK EFISIENSI
            st.subheader("Efisiensi Multiprocessing")

            parallel_summary = summary[
                summary["mode"] == "multiprocessing"
            ]

            if not parallel_summary.empty:

                fig_efficiency = px.bar(
                    parallel_summary,
                    x="metode",
                    y="efficiency",
                    text="efficiency",
                    labels={
                        "metode": "Jumlah Worker",
                        "efficiency": "Efisiensi (%)"
                    },
                    title="Efisiensi Berdasarkan Jumlah Worker"
                )

                st.plotly_chart(
                    fig_efficiency,
                    use_container_width=True
                )

            st.divider()

            # INTERPRETASI HASIL
            st.subheader("Interpretasi Hasil")

            if fastest_result["mode"] == "sequential":

                st.info(
                    "Pada pengujian ini, sequential memiliki "
                    "waktu eksekusi paling rendah. Hal ini dapat "
                    "terjadi karena overhead multiprocessing "
                    "lebih besar daripada keuntungan pembagian "
                    "pekerjaan pada ukuran dataset yang diuji."
                )

            else:

                st.success(
                    f"Konfigurasi tercepat adalah "
                    f"{fastest_result['metode']}."
                )

            st.caption(
                "Speedup dihitung dari median waktu sequential "
                "dibagi median waktu konfigurasi yang diuji. "
                "Nilai di bawah 1 menunjukkan konfigurasi tersebut "
                "lebih lambat daripada sequential."
            )


            # ==========================================
            # BENCHMARK SEQUENTIAL VS DISTRIBUTED
            # ==========================================

            st.divider()
            st.subheader("Benchmark Sistem Terdistribusi")

            distributed_file = (
                ROOT.parent
                / "benchmark_results"
                / "raw_distributed_benchmark.csv"
            )

            if distributed_file.exists():

                distributed_data = pd.read_csv(distributed_file)

                required_distributed = {
                    "mode", "workers", "repeat_no",
                    "record_count", "elapsed_s"
                }

                if not required_distributed.issubset(
                    distributed_data.columns
                ):
                    raise ValueError(
                        "Format CSV distributed tidak sesuai."
                    )

                distributed_summary = (
                    distributed_data
                    .groupby(["mode", "workers"], as_index=False)
                    .agg(
                        median_time=("elapsed_s", "median"),
                        average_time=("elapsed_s", "mean"),
                        total_runs=("repeat_no", "count"),
                        record_count=("record_count", "first")
                    )
                )

                baseline_rows = distributed_summary[
                    distributed_summary["mode"] == "sequential"
                ]

                if baseline_rows.empty:
                    raise ValueError(
                        "Baseline sequential distributed tidak ditemukan."
                    )

                baseline_time = baseline_rows.iloc[0]["median_time"]

                distributed_summary["speedup"] = (
                    baseline_time / distributed_summary["median_time"]
                )

                distributed_summary["throughput"] = (
                    distributed_summary["record_count"]
                    / distributed_summary["median_time"]
                )

                distributed_summary["efficiency"] = (
                    distributed_summary["speedup"]
                    / distributed_summary["workers"] * 100
                )

                distributed_summary["metode"] = (
                    distributed_summary["mode"].map({
                        "sequential": "Sequential (TCP)",
                        "distributed": "Distributed (3 Worker)"
                    })
                )

                st.caption(
                    "Pengukuran end-to-end melalui TCP Coordinator. "
                    "Hasil ini dipisahkan dari benchmark lokal."
                )

                st.subheader("Ringkasan Sequential vs Distributed")

                st.dataframe(
                    distributed_summary[
                        [
                            "metode",
                            "total_runs",
                            "median_time",
                            "average_time",
                            "throughput",
                            "speedup",
                            "efficiency"
                        ]
                    ].rename(columns={
                        "metode": "Metode",
                        "total_runs": "Jumlah Pengujian",
                        "median_time": "Median (detik)",
                        "average_time": "Rata-rata (detik)",
                        "throughput": "Throughput (data/detik)",
                        "speedup": "Speedup",
                        "efficiency": "Efisiensi (%)"
                    }).round(4),
                    use_container_width=True,
                    hide_index=True
                )

                st.subheader("Execution Time Distributed")

                fig_distributed_time = px.bar(
                    distributed_summary,
                    x="metode",
                    y="median_time",
                    color="mode",
                    text="median_time",
                    title="Median Waktu Sequential vs Distributed",
                    labels={
                        "metode": "Metode",
                        "median_time": "Waktu (detik)",
                        "mode": "Jenis Pemrosesan"
                    }
                )

                st.plotly_chart(
                    fig_distributed_time,
                    use_container_width=True
                )

                st.subheader("Speedup Distributed")

                fig_distributed_speedup = px.bar(
                    distributed_summary,
                    x="metode",
                    y="speedup",
                    color="mode",
                    text="speedup",
                    title="Speedup terhadap Sequential TCP",
                    labels={
                        "metode": "Metode",
                        "speedup": "Speedup",
                        "mode": "Jenis Pemrosesan"
                    }
                )

                fig_distributed_speedup.add_hline(
                    y=1,
                    line_dash="dash",
                    annotation_text="Baseline Sequential"
                )

                st.plotly_chart(
                    fig_distributed_speedup,
                    use_container_width=True
                )

                distributed_result = distributed_summary[
                    distributed_summary["mode"] == "distributed"
                ].iloc[0]

                if distributed_result["speedup"] > 1:
                    st.success(
                        "Distributed lebih cepat daripada Sequential "
                        "pada pengujian end-to-end ini."
                    )
                else:
                    st.info(
                        "Sequential lebih cepat daripada Distributed "
                        "pada pengujian end-to-end ini. Hal ini dapat "
                        "disebabkan overhead komunikasi dan koordinasi "
                        "pada ukuran dataset yang diuji."
                    )

            else:
                st.warning(
                    "File raw_distributed_benchmark.csv belum ditemukan."
                )


            show_status(
                "Data benchmark berhasil dibaca dari hasil pengujian.",
                "success"
            )

        except Exception as error:

            show_error(
                "Gagal menampilkan hasil benchmark.",
                str(error)
            )

    else:

        show_empty_state(
            "File raw_benchmark.csv belum ditemukan."
        )




# ==================================================
# 11. DISTRIBUTED SYSTEM
# ==================================================

elif page == "Distributed System":

    from distributed.client import Client

    st.header("Monitoring Distributed System")

    st.caption(
        "Monitoring coordinator, worker, dan database replication "
        "melalui koneksi TCP."
    )

    # Tombol refresh manual
    if st.button("Refresh Status", key="refresh_distributed"):
        st.rerun()

    st.divider()

    try:
        # Menghubungkan dashboard ke Coordinator
        client = Client(timeout=5)

        # Mengambil status aktual dari backend
        status_data = client.request("GET_STATUS")

        nodes = status_data.get("nodes", [])
        versions = status_data.get("versions", [])
        replication = status_data.get("replication", [])

        # ==========================================
        # STATUS COORDINATOR
        # ==========================================

        st.subheader("Status Coordinator")

        col1, col2, col3 = st.columns(3)

        col1.metric("Coordinator", "Terhubung")
        col2.metric("Worker Terdaftar", len(nodes))

        online_nodes = [
            node for node in nodes
            if node.get("status") == "ONLINE"
        ]

        col3.metric("Worker Online", len(online_nodes))

        show_status(
            "Dashboard berhasil terhubung dengan Coordinator TCP.",
            "success"
        )

        st.divider()

        # ==========================================
        # STATUS WORKER
        # ==========================================

        st.subheader("Status Worker Node")

        if nodes:

            columns = st.columns(3)

            for i, node in enumerate(nodes):

                with columns[i % 3]:

                    node_id = node.get("node_id", "Unknown")
                    node_status = node.get("status", "UNKNOWN")

                    show_node_status(
                        f"Node {node_id}",
                        node_status
                    )

                    st.caption(
                        f"Host: {node.get('host', '-')}"
                    )

                    st.caption(
                        f"Port: {node.get('port', '-')}"
                    )

                    st.caption(
                        f"Versi tersedia: "
                        f"{node.get('versions', [])}"
                    )

                    st.caption(
                        f"Task aktif: "
                        f"{len(node.get('active_tasks', []))}"
                    )

                    st.caption(
                        f"Heartbeat terakhir: "
                        f"{node.get('last_seen', '-')}"
                    )

            st.subheader("Detail Worker")

            node_table = pd.DataFrame(nodes)

            preferred_columns = [
                "node_id",
                "host",
                "port",
                "status",
                "versions",
                "active_tasks",
                "last_seen"
            ]

            available_columns = [
                col for col in preferred_columns
                if col in node_table.columns
            ]

            st.dataframe(
                node_table[available_columns],
                use_container_width=True,
                hide_index=True
            )

        else:

            show_empty_state(
                "Belum ada worker yang terdaftar pada Coordinator."
            )

        st.divider()

        # ==========================================
        # DATASET VERSION
        # ==========================================

        st.subheader("Dataset Version pada Coordinator")

        if versions:

            version_table = pd.DataFrame(versions)

            st.dataframe(
                version_table,
                use_container_width=True,
                hide_index=True
            )

        else:

            show_empty_state(
                "Belum ada versi dataset yang terdaftar."
            )

        st.divider()

        # ==========================================
        # DATABASE REPLICATION
        # ==========================================

        st.subheader("Database Replication")

        if replication:

            replication_table = pd.DataFrame(replication)

            st.dataframe(
                replication_table,
                use_container_width=True,
                hide_index=True
            )

            if "status" in replication_table.columns:

                successful = replication_table[
                    replication_table["status"] == "SYNCED"
                ]

                failed = replication_table[
                    replication_table["status"] == "FAILED"
                ]

                col1, col2 = st.columns(2)

                col1.metric(
                    "Replikasi Berhasil",
                    len(successful)
                )

                col2.metric(
                    "Replikasi Gagal",
                    len(failed)
                )

        else:

            show_empty_state(
                "Belum ada catatan aktivitas replikasi."
            )

        st.divider()

        # ==========================================
        # INFORMASI MONITORING
        # ==========================================

        st.subheader("Informasi Monitoring")

        st.markdown(
            """
            - Status worker diperoleh dari heartbeat Coordinator.
            - Worker dinyatakan offline apabila heartbeat melewati
              batas waktu yang ditentukan backend.
            - Dataset version menunjukkan versi snapshot yang
              tersimpan pada Coordinator.
            - Database replication menampilkan catatan sinkronisasi
              snapshot antar-node.
            """
        )

        st.caption(
            "Sumber informasi: GET_STATUS melalui distributed.client.Client."
        )

    except Exception as error:

        st.error(
            "Coordinator belum dapat dihubungi."
        )

        st.warning(
            "Pastikan Coordinator sudah dijalankan "
            "dan dapat diakses melalui TCP."
        )

        with st.expander("Detail kesalahan koneksi"):
            st.code(str(error))

        st.info(
            "Dashboard tetap dapat dibuka, tetapi informasi "
            "worker dan replikasi belum tersedia."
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
