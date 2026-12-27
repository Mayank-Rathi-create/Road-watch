"""
Backwards-compatible re-export of the municipal directory module.

Prefer importing from `civic_connect.municipalities` in new code.
"""

from civic_connect.municipalities import (
    MUNICIPAL_AUTHORITIES,
    find_nearest_municipality,
    haversine_distance,
    search_authorities,
)

__all__ = [
    "MUNICIPAL_AUTHORITIES",
    "find_nearest_municipality",
    "haversine_distance",
    "search_authorities",
]
