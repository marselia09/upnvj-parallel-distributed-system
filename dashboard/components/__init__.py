
"""Reusable Streamlit components for the dashboard."""

import math
import streamlit as st
import pandas as pd


def show_status(message: str, status: str = "info"):
    """Display a reusable status message."""

    status_types = {
        "success": st.success,
        "error": st.error,
        "warning": st.warning,
        "info": st.info
    }

    display = status_types.get(status, st.info)
    display(message)


def show_node_status(node_name: str, status: str):
    """Display the connection status of a distributed node."""

    normalized = str(status).strip().lower()

    if normalized in ("active", "online", "connected", "running"):
        st.success(f"{node_name}: Aktif")
    elif normalized in ("error", "failed", "offline"):
        st.error(f"{node_name}: Tidak aktif")
    else:
        st.warning(f"{node_name}: {status}")


def show_error(message: str, details: str = None):
    """Display an error message with optional technical details."""

    st.error(message)

    if details:
        with st.expander("Detail error"):
            st.code(details)


def show_empty_state(message: str = "Belum ada data tersedia."):
    """Display a consistent empty-data message."""

    st.info(message)


def paginate_dataframe(
    df: pd.DataFrame,
    page_size: int = 10,
    key: str = "table"
):
    """
    Display a dataframe with pagination controls.

    Returns:
        tuple: (visible_dataframe, current_page)
    """

    if page_size < 1:
        raise ValueError("page_size must be greater than zero.")

    total_rows = len(df)

    if total_rows == 0:
        show_empty_state()
        return df.copy(), 1

    total_pages = math.ceil(total_rows / page_size)

    state_key = f"{key}_page"

    if state_key not in st.session_state:
        st.session_state[state_key] = 1

    current_page = min(
        max(st.session_state[state_key], 1),
        total_pages
    )

    st.session_state[state_key] = current_page

    start = (current_page - 1) * page_size
    end = start + page_size

    visible_df = df.iloc[start:end]

    st.dataframe(
        visible_df,
        use_container_width=True,
        hide_index=True
    )

    col1, col2, col3 = st.columns([1, 2, 1])

    with col1:
        if st.button(
            "← Sebelumnya",
            key=f"{key}_previous",
            disabled=current_page <= 1
        ):
            st.session_state[state_key] -= 1
            st.rerun()

    with col2:
        st.markdown(
            f"<div style='text-align:center'>"
            f"Halaman {current_page} dari {total_pages}"
            f"<br>Menampilkan {start + 1}–"
            f"{min(end, total_rows)} dari {total_rows} data"
            f"</div>",
            unsafe_allow_html=True
        )

    with col3:
        if st.button(
            "Berikutnya →",
            key=f"{key}_next",
            disabled=current_page >= total_pages
        ):
            st.session_state[state_key] += 1
            st.rerun()

    return visible_df, current_page
