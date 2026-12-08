"""Dashboard data adapters: all reads/writes use the coordinator TCP client."""
import pandas as pd
import streamlit as st
from distributed.client import Client


@st.cache_data(ttl=15, show_spinner=False)
def snapshot_rows(host, port, version, checksum):
    client, rows, offset = Client(host, port, timeout=5), [], 0
    while True:
        page = client.request('DATA_QUERY', dict(version=version, offset=offset, limit=1000))
        rows.extend(page['rows'])
        offset += len(page['rows'])
        if offset >= page['total']:
            return rows
        if not page['rows']:
            raise ValueError('Snapshot pagination incomplete')


def academic_frames(rows, rules):
    grades = pd.DataFrame(rows)
    if grades.empty:
        return pd.DataFrame(), grades
    grades = grades.rename(columns={'nama_mk': 'mata_kuliah', 'nilai': 'nilai_akhir'})
    grades['grade'] = grades.nilai_akhir.apply(
        lambda score: next(band[1] for band in rules['bands'] if score >= band[0]))
    students = grades[['student_id', 'nim', 'nama', 'program_studi']].drop_duplicates()
    return students, grades


def submit(client, kind, payload):
    response = client.request(kind, payload)
    job_id = response['job_id']
    # Set before the monitor widget is rendered in this run, never on polling/reruns.
    st.session_state['last_submitted_job'] = job_id
    st.session_state['monitor_job'] = job_id
    if kind == 'RUN_BENCHMARK':
        st.session_state['last_benchmark_job'] = job_id
    st.success(f'Job diterima: {job_id}. Lihat monitor job di bawah.')
    return job_id
