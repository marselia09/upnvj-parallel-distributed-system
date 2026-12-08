"""Live controls and charts; calculations remain in shared backend services."""
import json
import pandas as pd
import plotly.express as px
import streamlit as st
from dashboard.backend import submit


def processing(client, version):
    st.header('Pemrosesan Nilai Akademik')
    mode = st.selectbox('Mode pemrosesan', ['sequential', 'multiprocessing', 'distributed'])
    workers = int(st.number_input('Jumlah process pool', 1, 64, 2)) if mode == 'multiprocessing' else None
    st.caption(f'Snapshot v{version}; semua mode memakai rules dan reducer yang sama.')
    if st.button('Jalankan pemrosesan', type='primary'):
        submit(client, 'SUBMIT_JOB', dict(version=version, mode=mode,
               options={'workers': workers} if workers else {}))


def benchmark_summary(report):
    frame = pd.DataFrame(report['raw_runs'])
    summary = frame.groupby(['mode', 'workers'], as_index=False).agg(
        median_time=('elapsed_s', 'median'), average_time=('elapsed_s', 'mean'),
        min_time=('elapsed_s', 'min'), max_time=('elapsed_s', 'max'),
        total_runs=('repeat_no', 'count'), record_count=('record_count', 'first'))
    baseline = summary[summary['mode'] == 'sequential'].iloc[0]['median_time']
    summary['speedup'] = summary['median_time'].apply(lambda value: baseline / value if value else None)
    summary['throughput'] = summary.apply(lambda row: row['record_count'] / row['median_time'] if row['median_time'] else None, axis=1)
    summary['efficiency'] = summary.apply(lambda row: row['speedup'] / row['workers'] * 100 if row['workers'] else None, axis=1)
    summary['metode'] = summary.apply(lambda row: 'Sequential' if row['mode'] == 'sequential'
        else f"{row['mode'].title()} ({int(row['workers'])} worker)", axis=1)
    return frame, summary


def show_benchmark(report, key):
    raw, summary = benchmark_summary(report)
    columns = st.columns(4)
    columns[0].metric('Jumlah Pengujian', len(raw))
    columns[1].metric('Jumlah Data', int(raw.iloc[0]['record_count']))
    columns[2].metric('Median Sequential', f"{summary[summary['mode'] == 'sequential'].iloc[0]['median_time']:.5f} s")
    fastest = summary.loc[summary.median_time.idxmin(), 'metode']
    columns[3].metric('Metode Tercepat', fastest)
    st.dataframe(summary, hide_index=True)
    for field, title in [('median_time', 'Execution Time'), ('speedup', 'Speedup'),
                         ('throughput', 'Throughput'), ('efficiency', 'Efficiency (%)')]:
        fig = px.bar(summary, x='metode', y=field, color='mode', title=title)
        if field == 'speedup':
            fig.add_hline(y=1, line_dash='dash')
        st.plotly_chart(fig, key=f'{key}_{field}', width='stretch')
    st.info('Sequential dapat lebih cepat pada dataset kecil karena overhead proses/jaringan. Angka ditampilkan sesuai pengukuran aktual.')
    with st.expander('Raw timing dan environment'):
        st.dataframe(raw, hide_index=True)
        st.json(report['environment'])
    st.download_button('Download raw CSV', raw.to_csv(index=False), f'{key}.csv', key=f'{key}_csv')


def benchmark(client, version, render=True):
    st.header('Analisis Kinerja Komputasi')
    st.caption('Eksperimen dijalankan sebagai background job pada coordinator; UI hanya submit dan polling.')
    workers = st.multiselect('Process pool sizes', [2, 4, 8], default=[2, 4, 8])
    repeats = int(st.number_input('Pengulangan', 1, 20, 5))
    include = st.checkbox('Sertakan benchmark sequential vs distributed (timing terpisah)')
    if st.button('Jalankan benchmark', disabled=not workers):
        submit(client, 'RUN_BENCHMARK', dict(version=version, workers=workers,
               repeats=repeats, include_distributed=include))
    history = client.request('GET_JOBS', {'limit': 100})['rows']
    completed = [row['job_id'] for row in history if row['mode'] == 'benchmark' and row['status'] == 'SUCCEEDED']
    if not completed:
        st.info('Belum ada benchmark selesai. Hasil tidak diganti CSV demo.')
        return
    selected = st.selectbox('Hasil benchmark tersimpan', completed)
    job = client.request('GET_JOB', {'job_id': selected})
    report = job['result']
    st.caption(f"Snapshot v{job['version']} · coordinator · experiment {report['environment']['experiment_id']}")
    if render:
        show_benchmark(report, f'{selected}_local')
    if render and report.get('distributed_report'):
        st.subheader('Sequential vs Distributed — End-to-end coordinator')
        st.caption('Termasuk read/persist dan transfer worker; tidak dicampur dengan compute-only process pool.')
        show_benchmark(report['distributed_report'], f'{selected}_network')
    st.download_button('Download report JSON', json.dumps(report, indent=2),
                       f'{selected}.json', mime='application/json')
    st.download_button('Download raw benchmark CSV', pd.DataFrame(report['raw_runs']).to_csv(index=False),
                       f'{selected}.csv', key=f'raw_{selected}')
    return report


@st.fragment(run_every=2)
def job_monitor(client):
    history = client.request('GET_JOBS', {'limit': 100})['rows']
    st.divider()
    st.subheader('Monitor job — polling setiap 2 detik')
    if not history:
        st.info('Belum ada job. Submit hanya dilakukan lewat tombol, bukan rerun.')
        return
    choices = {row['job_id']: row for row in history}
    if st.session_state.get('monitor_job') not in choices:
        st.session_state['monitor_job'] = history[0]['job_id']
    job_id = st.selectbox('Job', list(choices), key='monitor_job',
        format_func=lambda value: f"{choices[value]['mode']} · v{choices[value]['version']} · {value}")
    job = client.request('GET_JOB', {'job_id': job_id})
    st.write(f"**{job['status']}** · snapshot v{job['version']} · {job_id}")
    if job['error']:
        st.error(job['error'])
    if job.get('tasks'):
        st.dataframe(pd.DataFrame(job['tasks']), hide_index=True)
    if job['status'] == 'SUCCEEDED':
        if job['kind'] == 'processing':
            result = client.get_all_results(job_id)
            st.caption(f"{len(result['rows'])} mahasiswa · {result['statistics']['record_count']} nilai")
            st.dataframe(pd.DataFrame(result['rows']), hide_index=True)
            with st.expander('Statistik gabungan dan ranking'):
                st.json(result['statistics'])
            st.download_button('Download hasil processing', pd.DataFrame(result['rows']).to_csv(index=False),
                               f'{job_id}.csv', key=f'result_{job_id}')
        else:
            st.json(job.get('result'), expanded=False)
    with st.expander('Riwayat job backend'):
        st.dataframe(pd.DataFrame(history), hide_index=True)
