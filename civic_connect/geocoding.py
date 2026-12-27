"""OpenStreetMap Nominatim geocoding helpers with thread-safe in-memory caching."""

import threading
import time
from typing import Any, Dict, Optional, Tuple

from geopy.geocoders import Nominatim

from civic_connect.config import NOMINATIM_UA

_CACHE_TTL_SECONDS = 3600
_cache_lock = threading.Lock()
_reverse_cache: Dict[Tuple[float, float], Tuple[float, str, Dict[str, Any]]] = {}


def _get_geolocator() -> Nominatim:
    return Nominatim(user_agent=NOMINATIM_UA, timeout=8)


def reverse_geocode_full(lat: float, lng: float) -> Tuple[str, Dict[str, Any]]:
    """Return (formatted_address, raw_address_dict) for coordinates."""
    key = (round(lat, 5), round(lng, 5))
    now = time.monotonic()

    with _cache_lock:
        cached = _reverse_cache.get(key)
        if cached and now - cached[0] < _CACHE_TTL_SECONDS:
            return cached[1], dict(cached[2])

    try:
        loc = _get_geolocator().reverse(key, language="en")
        if loc:
            formatted = loc.address or ""
            raw_addr = getattr(loc, "raw", {}).get("address", {})
            with _cache_lock:
                _reverse_cache[key] = (now, formatted, dict(raw_addr))
            return formatted, dict(raw_addr)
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
