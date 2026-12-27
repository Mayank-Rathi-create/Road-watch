"""Streamlit UI orchestration for Civic-Connect."""

import streamlit as st

from civic_connect.storage import load_reports
from civic_connect.ui.map_tab import render_map_tab
from civic_connect.ui.report_tab import render_report_tab
from civic_connect.ui.state import init_session_state
from civic_connect.ui.styles import set_page_background
from civic_connect.ui.track_tab import render_track_tab


def run_app() -> None:
    """Configure the Streamlit page and render the three main tabs."""
    st.set_page_config(page_title="Civic-Connect", page_icon="🏙️", layout="centered")
    set_page_background()
    init_session_state()

    reports = load_reports()

    st.title("Civic Connect")
    tab_report, tab_map, tab_track = st.tabs(["Report", "Map", "Track"])

    with tab_report:
        render_report_tab(reports)
    with tab_map:
        render_map_tab(reports)
    with tab_track:
        render_track_tab(reports)

    st.divider()
    st.caption("Demo build: data is stored on this machine only.")
