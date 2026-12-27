"""Municipal Authority Directory & Nearest Office Locator for Civic-Connect."""

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

_DATA_FILE = Path(__file__).resolve().parent / "data" / "municipalities.json"


def _load_authorities() -> List[Dict[str, Any]]:
    with _DATA_FILE.open(encoding="utf-8") as fh:
        return json.load(fh)


MUNICIPAL_AUTHORITIES: List[Dict[str, Any]] = _load_authorities()


def haversine_distance(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate the great-circle distance between two points in kilometers."""
    r = 6371.0  # Earth radius in km
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * (math.sin(delta_lambda / 2) ** 2)
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return r * c


def _match_by_alias(
    lat: float,
    lng: float,
    address_details: Dict[str, Any],
    max_alias_distance_km: float = 120.0,
) -> Optional[Dict[str, Any]]:
    """Return a known authority if any address token matches its city or alias."""
    extracted_tokens = set()
    for key in (
        "city",
        "town",
        "municipality",
        "city_district",
        "suburb",
        "county",
        "state_district",
        "state",
    ):
        value = address_details.get(key)
        if isinstance(value, str) and value.strip():
            extracted_tokens.add(value.strip().lower())

    if not extracted_tokens:
        return None

    for auth in MUNICIPAL_AUTHORITIES:
        aliases = {a.lower() for a in auth.get("aliases", [])}
        aliases.add(auth["city"].lower())
        if aliases.intersection(extracted_tokens):
            dist = haversine_distance(lat, lng, auth["lat"], auth["lng"])
            if dist <= max_alias_distance_km:
                result = dict(auth)
                result["distance_km"] = round(dist, 1)
                result["match_type"] = "alias_match"
                return result
    return None


def _build_inferred_authority(
    lat: float,
    lng: float,
    address_details: Dict[str, Any],
    nearest_auth: Optional[Dict[str, Any]],
    min_dist: float,
) -> Dict[str, Any]:
    """Build a fallback authority profile from reverse-geocoded local admin metadata."""
    city_name = (
        address_details.get("city")
        or address_details.get("town")
        or address_details.get("municipality")
        or address_details.get("county")
        or address_details.get("state_district")
        or "Local"
    ).title()

    state_name = address_details.get("state", "").title()
    clean_slug = "".join(c for c in city_name.lower() if c.isalnum()) or "civic"
    dist_val = round(min_dist, 1) if nearest_auth else 0.0

    alt_emails = [f"complaints@{clean_slug}municipality.org"]
    if nearest_auth:
        alt_emails.append(
            f"{nearest_auth['email']} ({nearest_auth['short']} - {round(min_dist, 1)} km)"
        )

    return {
        "name": f"{city_name} Municipal Council / Civic Body",
        "short": f"{city_name} ULB",
        "city": city_name,
        "state": state_name,
        "lat": lat,
        "lng": lng,
        "email": f"grievance.{clean_slug}@gov.in",
        "alt_emails": alt_emails,
        "helpline": "1800-Local-Gov",
        "portal": f"https://{clean_slug}.gov.in",
        "distance_km": dist_val,
        "match_type": "inferred",
    }


def find_nearest_municipality(
    lat: float,
    lng: float,
    address_details: Optional[Dict[str, Any]] = None,
    max_radius_km: float = 80.0,
) -> Dict[str, Any]:
    """
    Find the most suitable municipal authority for (lat, lng) and optional OSM address details.

    Strategy:
    1. Match address tokens against known authority cities and aliases (within 120 km).
    2. Otherwise pick the closest registered office within `max_radius_km`.
    3. Otherwise infer a local municipal authority profile from the reverse-geocoded address.
    """
    details = address_details or {}

    alias_match = _match_by_alias(lat, lng, details)
    if alias_match:
        return alias_match

    nearest_auth: Optional[Dict[str, Any]] = None
    min_dist = float("inf")
    for auth in MUNICIPAL_AUTHORITIES:
        dist = haversine_distance(lat, lng, auth["lat"], auth["lng"])
        if dist < min_dist:
            min_dist = dist
            nearest_auth = auth

    if nearest_auth and min_dist <= max_radius_km:
        result = dict(nearest_auth)
        result["distance_km"] = round(min_dist, 1)
        result["match_type"] = "proximity"
        return result

    return _build_inferred_authority(lat, lng, details, nearest_auth, min_dist)


def search_authorities(query: str, limit: int = 8) -> List[Dict[str, Any]]:
    """Search registered municipal authorities by name, city, state, or alias."""
    if not query:
        return MUNICIPAL_AUTHORITIES[:limit]

    q = query.strip().lower()
    matches = []
    for auth in MUNICIPAL_AUTHORITIES:
        score = 0
        if q == auth["city"].lower() or q == auth["short"].lower():
            score = 100
        elif q in auth["name"].lower():
            score = 80
        elif q in auth["city"].lower():
            score = 70
        elif any(q in alias for alias in auth.get("aliases", [])):
            score = 60
        elif q in auth["state"].lower():
            score = 40

        if score > 0:
            matches.append((score, auth))

    matches.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in matches[:limit]]
