"""Streamlit session state initialization and location-sync helpers."""

from typing import Any, Dict, Optional

import streamlit as st

from civic_connect.geocoding import reverse_geocode_full
from civic_connect.municipalities import find_nearest_municipality


def init_session_state() -> None:
    """Initialize default session state keys required across tabs."""
    ss = st.session_state
    ss.setdefault("pin", None)
    ss.setdefault("form_id", 0)
    ss.setdefault("last", None)  # last submitted (report, authority_email)
    ss.setdefault("gps_last", None)  # last GPS fix already applied
    ss.setdefault("addr_msg", None)
    ss.setdefault("nearest_auth", None)
    ss.setdefault("last_detected_pin", None)


def reset_report_form() -> None:
    """Clear submission and location state to start a fresh report."""
    ss = st.session_state
    ss.last = None
    ss.pin = None
    ss.addr_msg = None
    ss.nearest_auth = None
    ss.last_detected_pin = None
    ss.last_typed_addr = None
    ss.form_id += 1


def detect_authority_for_pin(
    lat: float,
    lng: float,
    raw_details: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Detect the nearest municipality and sync it into session state for the active form."""
    ss = st.session_state
    fid = ss.form_id
    auth = find_nearest_municipality(lat, lng, raw_details)
    ss.nearest_auth = auth
    ss[f"auth{fid}"] = auth["email"]
    ss.last_detected_pin = [lat, lng]
    return auth


def apply_pin_location(
    lat: float,
    lng: float,
    raw_details: Optional[Dict[str, Any]] = None,
    *,
    update_address: bool = True,
    detected_pin: Optional[list] = None,
    addr_msg: Optional[tuple] = None,
) -> None:
    """Update the active map pin, address input, and nearest municipal authority."""
    ss = st.session_state
    fid = ss.form_id
    ss.pin = [lat, lng]

    details = raw_details
    if details is None and update_address:
        addr, details = reverse_geocode_full(lat, lng)
        if addr:
            ss[f"addr{fid}"] = addr

    if addr_msg is not None:
        ss.addr_msg = addr_msg

    detect_authority_for_pin(lat, lng, details)
    if detected_pin is not None:
        ss.last_detected_pin = detected_pin


def fill_address_from_pin() -> None:
    """Button callback: populate address and nearest municipality from the current pin."""
    ss = st.session_state
    if not ss.pin:
        return
    addr, raw_details = reverse_geocode_full(*ss.pin)
    if addr:
        ss[f"addr{ss.form_id}"] = addr
        ss.addr_msg = ("ok", addr)
    else:
        ss.addr_msg = ("warn", "Could not look up an address for this pin. Please type it in.")
    detect_authority_for_pin(ss.pin[0], ss.pin[1], raw_details)
