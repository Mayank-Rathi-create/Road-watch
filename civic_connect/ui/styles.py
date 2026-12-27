"""Background styling and reusable HTML card components for Streamlit."""

import base64
import html
from typing import Any, Dict

import streamlit as st

from civic_connect.config import BACKGROUND_IMAGE


def set_page_background() -> None:
    """Apply the rainy road AI detection image as the full-viewport background."""
    if not BACKGROUND_IMAGE.exists():
        return
    try:
        encoded = base64.b64encode(BACKGROUND_IMAGE.read_bytes()).decode("utf-8")
        st.markdown(
            f"""
            <style>
            [data-testid="stAppViewContainer"], .stApp {{
                background-image: linear-gradient(rgba(14, 17, 23, 0.82), rgba(14, 17, 23, 0.88)),
                                  url("data:image/png;base64,{encoded}");
                background-size: cover;
                background-position: center center;
                background-repeat: no-repeat;
                background-attachment: fixed;
            }}
            [data-testid="stHeader"] {{
                background-color: transparent !important;
            }}
            </style>
            """,
            unsafe_allow_html=True,
        )
    except Exception:
        pass


def render_submitted_authority_card(auth_name: str, email: str) -> None:
    """Render the confirmation card displaying the targeted municipal authority."""
    safe_name = html.escape(auth_name)
    safe_email = html.escape(email)
    st.markdown(
        f"""
        <div style="background: rgba(16, 185, 129, 0.12); border: 1px solid rgba(16, 185, 129, 0.35); border-radius: 8px; padding: 12px 16px; margin: 12px 0;">
            <div style="font-weight: 600; color: #6ee7b7; font-size: 0.95rem;">🏛️ Targeted Authority: {safe_name}</div>
            <div style="color: #cbd5e1; font-size: 0.85rem; margin-top: 4px;">Destination email: <code>{safe_email}</code></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_nearest_authority_card(auth: Dict[str, Any]) -> None:
    """Render the info card showing the nearest detected municipal office."""
    dist_km = auth.get("distance_km")
    dist_badge = f"~{dist_km} km away" if dist_km is not None else "detected"
    safe_name = html.escape(str(auth["name"]))
    safe_badge = html.escape(dist_badge)
    safe_helpline = html.escape(str(auth.get("helpline", "1533")))
    safe_email = html.escape(str(auth["email"]))

    st.markdown(
        f"""
        <div style="background: rgba(15, 23, 42, 0.75); border: 1px solid rgba(59, 130, 246, 0.4); border-radius: 8px; padding: 11px 15px; margin-bottom: 10px;">
            <div style="display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap;">
                <div>
                    <span style="color: #60a5fa; font-weight: 600; font-size: 0.92rem;">🏛️ Nearest Municipal Office:</span>
                    <span style="color: #f8fafc; font-weight: 600; font-size: 0.95rem; margin-left: 6px;">{safe_name}</span>
                    <span style="background: rgba(59, 130, 246, 0.25); color: #bfdbfe; font-size: 0.75rem; padding: 2px 7px; border-radius: 10px; margin-left: 6px;">{safe_badge}</span>
                </div>
                <div style="color: #cbd5e1; font-size: 0.8rem; margin-top: 3px;">
                    📞 Helpline: <b>{safe_helpline}</b>
                </div>
            </div>
            <div style="font-size: 0.8rem; color: #94a3b8; margin-top: 5px;">
                Official complaint inbox: <span style="color: #38bdf8; font-family: monospace; background: rgba(0,0,0,0.3); padding: 1px 5px; border-radius: 4px;">{safe_email}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
