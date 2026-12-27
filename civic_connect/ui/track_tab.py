"""Complaint tracking tab for Civic-Connect."""

from datetime import date
from pathlib import Path
from typing import Any, Dict, List

import streamlit as st

from civic_connect.config import RESOLVED_STATUS_INDEX, STATUSES, get_local_now
from civic_connect.services import (
    cat_of,
    deadline_text,
    due_date,
    fmt_date,
    format_when,
    human_days,
    is_overdue,
    target_days,
)
from civic_connect.storage import save_reports


def render_track_tab(reports: List[Dict[str, Any]]) -> None:
    """Render reference lookup and 5-stage complaint status tracking."""
    st.subheader("Track a complaint")
    ref_in = st.text_input("Reference number", placeholder="CC-2026-123456").strip().upper()
    if not ref_in:
        return

    rep = next((r for r in reports if r["ref"] == ref_in), None)
    if rep is None:
        st.error("No report found with that reference on this machine.")
        return

    st.markdown(f"### {rep['ref']} · {STATUSES[rep['status']]}")
    auth_info = (
        f" · Authority: **{rep['authority_name']}** ({rep.get('authority_email', '')})"
        if rep.get("authority_name")
        else ""
    )
    st.caption(
        f"{cat_of(rep)} · {rep['address'] or 'Pinned location'} · {rep['severity']} · "
        f"{rep.get('votes', 0)} upvotes{auth_info} · observed {format_when(rep.get('when', ''))}"
    )

    due = due_date(rep)
    total = rep.get("target_days") or target_days(cat_of(rep), rep.get("severity", "Medium"))
    if rep["status"] >= RESOLVED_STATUS_INDEX:
        done = rep.get("resolved_on")
        if done:
            late = (date.fromisoformat(done) - due).days
            outcome = (
                "(within the target time)."
                if late <= 0
                else f"({late} day{'s' if late != 1 else ''} after the target date)."
            )
            st.success(f"Resolved on {fmt_date(date.fromisoformat(done))} {outcome}")
        else:
            st.success("Resolved.")
    elif is_overdue(rep):
        st.error(f"Target date was {fmt_date(due)}. This report is {deadline_text(rep)}.")
    else:
        st.info(
            f"Target: within {human_days(total)}, by {fmt_date(due)} ({deadline_text(rep)}). "
            "This is a target, not a guarantee."
        )

    if Path(rep["photo"]).exists():
        st.image(rep["photo"], width=240)
    st.progress((rep["status"] + 1) / len(STATUSES))
    for i, status_label in enumerate(STATUSES):
        st.markdown(f"{'✅' if i <= rep['status'] else '⬜'} {status_label}")

    if rep["status"] < RESOLVED_STATUS_INDEX:
        if st.button("Demo: advance status"):
            rep["status"] += 1
            if rep["status"] >= RESOLVED_STATUS_INDEX:
                rep["resolved_on"] = get_local_now().date().isoformat()
            save_reports(reports)
            st.rerun()
        st.caption("In a live system the municipality updates this. The button only simulates it.")
