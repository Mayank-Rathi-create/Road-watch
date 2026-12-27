"""OpenStreetMap Nominatim geocoding helpers with Streamlit caching."""

from typing import Any, Dict, Optional, Tuple

import streamlit as st
from geopy.geocoders import Nominatim

from civic_connect.config import NOMINATIM_UA


def _get_geolocator() -> Nominatim:
    return Nominatim(user_agent=NOMINATIM_UA, timeout=8)


@st.cache_data(show_spinner=False, ttl=3600)
def reverse_geocode_full(lat: float, lng: float) -> Tuple[str, Dict[str, Any]]:
    """Return (formatted_address, raw_address_dict) for coordinates."""
    try:
        loc = _get_geolocator().reverse((round(lat, 5), round(lng, 5)), language="en")
        if loc:
            raw_addr = getattr(loc, "raw", {}).get("address", {})
            return loc.address or "", raw_addr
    except Exception:
        pass
    return "", {}


def get_address_details(lat: float, lng: float) -> Dict[str, Any]:
    """Return raw OpenStreetMap address breakdown for municipal lookup."""
    _, raw = reverse_geocode_full(lat, lng)
    return raw


def forward_geocode(query: str) -> Optional[Tuple[float, float, Dict[str, Any]]]:
    """Resolve a free-text address query into (lat, lng, raw_address_dict)."""
    cleaned = query.strip()
    if not cleaned:
        return None
    try:
        loc = _get_geolocator().geocode(cleaned, language="en")
        if loc:
            raw_addr = getattr(loc, "raw", {}).get("address", {})
            return loc.latitude, loc.longitude, raw_addr
    except Exception:
        pass
    return None
