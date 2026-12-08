
import streamlit as st
import pandas as pd
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dashboard.charts import (
    grade_distribution_chart,
    average_by_course_chart,
    average_by_program_chart,
    score_distribution_chart,
    benchmark_time_chart,
    benchmark_speedup_chart
)

from dashboard.components import (
    show_status,
    show_node_status,
    show_error,
    show_empty_state,
    paginate_dataframe
)
from config.settings import Settings
from distributed.client import Client
from dashboard.backend import snapshot_rows, academic_frames, submit
from dashboard.views import processing as render_processing, benchmark as render_benchmark_controls, job_monitor


# ==================================================
# 1. KONFIGURASI
# ==================================================

st.set_page_config(
    page_title="Dashboard Akademik FIK UPNVJ",
    page_icon="🎓",
    layout="wide"
)

ROOT = Path(__file__).resolve().parent

st.title("Dashboard Pengolahan Nilai Mahasiswa")
st.caption(
    "Fakultas Ilmu Komputer | "
    "Universitas Pembangunan Nasional Veteran Jakarta"
)

st.divider()

host = st.sidebar.text_input('Coordinator host', Settings().host)
port = int(st.sidebar.number_input('Coordinator port', 1, 65535, Settings().port))
st.sidebar.button('Refresh status')
endpoint = (host, port)
if st.session_state.get('backend_endpoint') != endpoint:
    for key in ('monitor_job', 'last_benchmark_job', 'last_submitted_job', 'dataset_version'):
        st.session_state.pop(key, None)
    st.session_state['backend_endpoint'] = endpoint
client = Client(host, port, timeout=3)
try:
    backend_status = client.request('GET_STATUS')
    grading_rules = backend_status['rules']
except (OSError, ValueError, KeyError) as error:
    st.error(f'Backend tidak terhubung atau belum mendukung integrasi terbaru: {error}')
    st.code('python -m scripts.run_cluster --port 5100 --worker-ports 5101 5102 5103')
    st.stop()

if st.sidebar.button('Generate dataset utama (500 × 5)'):
    try:
        submit(client, 'GENERATE_DATA', {'record_count': 2500, 'seed': 42})
    except (OSError, ValueError) as error:
        st.error(str(error))
versions = [item['version'] for item in backend_status['versions']]
if not versions:
    st.info('Belum ada snapshot. Generate dataset, tunggu SUCCEEDED, lalu klik Refresh status.')
    job_monitor(client)
    st.stop()
if st.sidebar.button('Gunakan snapshot terbaru'):
    st.session_state['dataset_version'] = versions[-1]
version = st.sidebar.selectbox('Snapshot version', versions, index=len(versions) - 1, key='dataset_version')
manifest = next(item for item in backend_status['versions'] if item['version'] == version)
st.caption(f"Sumber: TCP {host}:{port} · snapshot v{version} · rules {backend_status['rules_hash'][:12]}")


# ==================================================
# 2. FUNGSI BANTU
# ==================================================

def calculate_grade(score):
    if pd.isna(score):
        return "Belum ada"
    return next(band[1] for band in grading_rules['bands'] if score >= band[0])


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
# 3. DATA AKADEMIK DARI SNAPSHOT BACKEND
# ==================================================

try:
    students, grades = academic_frames(snapshot_rows(host, port, version, manifest['sha256']), grading_rules)
except (OSError, ValueError) as error:
    st.error(f'Gagal membaca snapshot backend: {error}')
    st.stop()
data_source = f'TCP {host}:{port}, snapshot v{version}'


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
        "Processing",
        "Benchmark",
        "Distributed System",
        "Documentation"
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

    if st.button('Validasi dataset'):
        try:
            st.json(client.request('VALIDATE_DATA', {'version': version}))
        except (OSError, ValueError) as error:
            st.error(str(error))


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
                na=False,
                regex=False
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
        with st.form('grade_update'):
            st.caption('Update nilai memakai primary terbaru; snapshot lama tetap tersedia.')
            student_id = int(st.number_input('Student ID', min_value=1, value=1))
            code = st.selectbox('Kode mata kuliah', sorted(grades['kode_mk'].unique()))
            score = st.number_input('Nilai baru', 0.0, 100.0, 75.0)
            if st.form_submit_button('Update nilai dan publish snapshot'):
                try:
                    submit(client, 'DATA_MUTATION', dict(version=version, operation='update_grade', entity='grades',
                        data=dict(student_id=student_id, kode_mk=code, nilai=score)))
                except (OSError, ValueError) as error:
                    st.error(str(error))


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

elif page == 'Processing':
    try:
        render_processing(client, version)
    except (OSError, ValueError) as error:
        st.error(str(error))

elif page == "Benchmark":

    import plotly.express as px

    report = None
    try:
        report = render_benchmark_controls(client, version, render=False)
    except (OSError, ValueError) as error:
        st.error(str(error))

    if report is not None:

        try:
            benchmark = pd.DataFrame(report['raw_runs'])
            st.caption(f"Snapshot v{report['environment']['dataset_version']} · eksekusi coordinator · rules {report['environment']['rules_hash'][:12]}")
            with st.expander('Environment dan batas pengukuran'):
                st.json(report['environment'])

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
                f"{benchmark['repeat_no'].nunique()} kali pengulangan pada setiap konfigurasi."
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

            distributed_report = report.get('distributed_report')

            if distributed_report is not None:

                distributed_data = pd.DataFrame(distributed_report['raw_runs'])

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
                    "Pengukuran end-to-end coordinator, termasuk snapshot read, "
                    "task TCP dan final persistence; polling client tidak termasuk. "
                    "Hasil ini dipisahkan dari compute-only multiprocessing."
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
                    "Centang benchmark distributed saat menjalankan eksperimen untuk menampilkan hasil jaringan."
                )


            show_status(
                "Data benchmark berhasil dibaca dari hasil job coordinator.",
                "success"
            )

        except Exception as error:

            show_error(
                "Gagal menampilkan hasil benchmark.",
                str(error)
            )

    else:

        show_empty_state(
            "Belum ada benchmark backend yang selesai."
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
        client = Client(host, port, timeout=5)

        # Mengambil status aktual dari backend
        status_data = client.request("GET_STATUS")

        nodes = status_data.get("nodes", [])
        versions = status_data.get("versions", [])
        replication = status_data.get("replication", [])
        if st.button('Sinkronkan snapshot ke worker online'):
            submit(client, 'SYNC_REQUEST', {'version': version})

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
        if nodes:
            node_ids = [node['node_id'] for node in nodes]
            source_id = st.selectbox('Worker pengirim', node_ids)
            target_id = st.selectbox('Worker tujuan', node_ids, index=min(1, len(node_ids) - 1))
            if st.button('Cek peer langsung'):
                source = next(node for node in nodes if node['node_id'] == source_id)
                target = next(node for node in nodes if node['node_id'] == target_id)
                st.json(Client(source['host'], source['port']).request('CHECK_PEER',
                        {'host': target['host'], 'port': target['port']}))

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


elif page == 'Documentation':
    st.header('Dokumentasi dan Cara Menjalankan')
    st.markdown('Multiprocessing dipakai untuk pengolahan nilai mahasiswa. Sistem terdistribusi '
                'menggunakan socket client–server dan replication. Semua halaman membaca snapshot '
                'dan hasil melalui coordinator TCP; tidak ada fallback dataset demo.')
    st.code('python -m scripts.run_cluster --port 5100 --worker-ports 5101 5102 5103\n'
            'DPSDPS_PORT=5100 python -m streamlit run dashboard/app.py\n'
            'python -m scripts.run_benchmark --port 5100 --remote')
    st.json(grading_rules)

try:
    job_monitor(client)
except (OSError, ValueError) as error:
    st.error(f'Polling job gagal: {error}')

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
