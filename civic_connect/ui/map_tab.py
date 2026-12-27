"""Reports overview map tab for Civic-Connect."""

from pathlib import Path
from typing import Any, Dict, List

import folium
import streamlit as st
from streamlit_folium import st_folium

from civic_connect.config import CATEGORIES, CENTER, RESOLVED_STATUS_INDEX, STATUSES
from civic_connect.services import (
    cat_of,
    deadline_text,
    due_date,
    fmt_date,
    is_overdue,
    status_color,
)


def render_map_tab(reports: List[Dict[str, Any]]) -> None:
    """Render the interactive map overview and recent reports list."""
    st.subheader("Reports map")
    flt = st.selectbox("Show", ["All problems"] + list(CATEGORIES), key="mapfilter")
    shown = [r for r in reports if flt == "All problems" or cat_of(r) == flt]

    resolved = sum(1 for r in shown if r["status"] >= RESOLVED_STATUS_INDEX)
    overdue = sum(1 for r in shown if is_overdue(r))
    col_total, col_open, col_overdue, col_resolved = st.columns(4)
    col_total.metric("Total", len(shown))
    col_open.metric("Open", len(shown) - resolved)
    col_overdue.metric("Overdue", overdue)
    col_resolved.metric("Resolved", resolved)

    overview_map = folium.Map(location=CENTER, zoom_start=12)
    for rep in shown:
        folium.Marker(
            [rep["lat"], rep["lng"]],
            popup=f"{rep['ref']} · {cat_of(rep)} · {STATUSES[rep['status']]} · {deadline_text(rep)}",
            icon=folium.Icon(color=status_color(rep["status"])),
        ).add_to(overview_map)
    st_folium(overview_map, height=420, use_container_width=True, returned_objects=[], key="bigmap")
    st.caption("Red: submitted. Orange: in progress. Green: resolved.")

    st.markdown("**Recent reports**")
    if not shown:
        st.write("No reports yet.")
    for rep in reversed(shown[-8:]):
        col_img, col_txt = st.columns([1, 4])
        if Path(rep["photo"]).exists():
            col_img.image(rep["photo"], width=70)
        col_txt.markdown(
            f"**{rep['ref']}** · {cat_of(rep)} · {STATUSES[rep['status']]}  \n"
            f"{rep['address'] or 'Pinned location'} · {rep['severity']} · {rep.get('votes', 0)} upvotes  \n"
            f"Target: {fmt_date(due_date(rep))} ({deadline_text(rep)})"
        )
