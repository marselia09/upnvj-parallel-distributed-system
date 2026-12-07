
"""Reusable charts for academic statistics and benchmark results."""

import pandas as pd
import plotly.express as px


def grade_distribution_chart(
    df: pd.DataFrame,
    grade_col: str = "grade"
):
    """Create a chart showing the distribution of student grades."""

    if grade_col not in df.columns:
        raise ValueError(f"Column '{grade_col}' not found.")

    counts = (
        df[grade_col]
        .fillna("Belum ada")
        .value_counts()
        .rename_axis("Predikat")
        .reset_index(name="Jumlah")
    )

    fig = px.pie(
        counts,
        names="Predikat",
        values="Jumlah",
        hole=0.45,
        title="Distribusi Predikat Nilai"
    )

    fig.update_layout(
        legend_title="Predikat",
        margin=dict(t=55, b=20, l=20, r=20)
    )

    return fig


def average_by_course_chart(
    df: pd.DataFrame,
    course_col: str = "mata_kuliah",
    score_col: str = "nilai_akhir"
):
    """Create a chart showing average grades by course."""

    required = [course_col, score_col]

    for col in required:
        if col not in df.columns:
            raise ValueError(f"Column '{col}' not found.")

    summary = (
        df.groupby(course_col)[score_col]
        .mean()
        .reset_index()
    )

    fig = px.bar(
        summary,
        x=course_col,
        y=score_col,
        text_auto=".2f",
        title="Rata-rata Nilai per Mata Kuliah",
        labels={
            course_col: "Mata Kuliah",
            score_col: "Rata-rata Nilai"
        }
    )

    fig.update_layout(
        xaxis_tickangle=-25,
        margin=dict(t=55, b=80)
    )

    return fig


def average_by_program_chart(
    df: pd.DataFrame,
    program_col: str = "program_studi",
    score_col: str = "nilai_akhir"
):
    """Create a chart showing average grades by study program."""

    required = [program_col, score_col]

    for col in required:
        if col not in df.columns:
            raise ValueError(f"Column '{col}' not found.")

    summary = (
        df.groupby(program_col)[score_col]
        .mean()
        .reset_index()
    )

    fig = px.bar(
        summary,
        x=program_col,
        y=score_col,
        color=program_col,
        text_auto=".2f",
        title="Rata-rata Nilai per Program Studi"
    )

    fig.update_layout(
        showlegend=False,
        xaxis_title="Program Studi",
        yaxis_title="Rata-rata Nilai",
        margin=dict(t=55, b=80)
    )

    return fig


def score_distribution_chart(
    df: pd.DataFrame,
    score_col: str = "nilai_akhir"
):
    """Create a histogram of final student scores."""

    if score_col not in df.columns:
        raise ValueError(f"Column '{score_col}' not found.")

    fig = px.histogram(
        df,
        x=score_col,
        nbins=20,
        title="Distribusi Nilai Akhir",
        labels={score_col: "Nilai Akhir"}
    )

    fig.update_layout(
        yaxis_title="Jumlah Rekaman",
        margin=dict(t=55, b=40)
    )

    return fig


def benchmark_time_chart(
    df: pd.DataFrame,
    method_col: str = "metode",
    time_col: str = "execution_time"
):
    """Compare execution time from actual benchmark results."""

    required = [method_col, time_col]

    for col in required:
        if col not in df.columns:
            raise ValueError(f"Column '{col}' not found.")

    fig = px.bar(
        df,
        x=method_col,
        y=time_col,
        color=method_col,
        text_auto=".4f",
        title="Perbandingan Execution Time",
        labels={
            method_col: "Metode Pemrosesan",
            time_col: "Waktu Eksekusi (detik)"
        }
    )

    fig.update_layout(
        showlegend=False,
        margin=dict(t=55, b=40)
    )

    return fig


def benchmark_speedup_chart(
    df: pd.DataFrame,
    method_col: str = "metode",
    speedup_col: str = "speedup"
):
    """Visualize speedup values from benchmark results."""

    required = [method_col, speedup_col]

    for col in required:
        if col not in df.columns:
            raise ValueError(f"Column '{col}' not found.")

    fig = px.bar(
        df,
        x=method_col,
        y=speedup_col,
        color=method_col,
        text_auto=".3f",
        title="Perbandingan Speedup",
        labels={
            method_col: "Metode Pemrosesan",
            speedup_col: "Speedup"
        }
    )

    fig.update_layout(
        showlegend=False,
        margin=dict(t=55, b=40)
    )

    return fig
