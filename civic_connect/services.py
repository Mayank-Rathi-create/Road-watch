"""Core domain logic: duplicate detection, SLA calculations, formatting, and email links."""

import math
import urllib.parse
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from civic_connect.config import (
    CATEGORIES,
    DUP_RADIUS_M,
    LEGACY_CATEGORY,
    RESOLVED_STATUS_INDEX,
    SEV_FACTOR,
    get_local_now,
)


def distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Equirectangular approximation in metres, accurate for short distances."""
    r = 6371000
    x = math.radians(lng2 - lng1) * math.cos(math.radians((lat1 + lat2) / 2))
    y = math.radians(lat2 - lat1)
    return math.hypot(x, y) * r


def cat_of(rep: Dict[str, Any]) -> str:
    """Return the category of a report, falling back for legacy records."""
    return rep.get("category", LEGACY_CATEGORY)


def find_duplicate(
    reports: List[Dict[str, Any]],
    lat: float,
    lng: float,
    category: str,
) -> Optional[Dict[str, Any]]:
    """Find an open report of the same category within DUP_RADIUS_M metres."""
    for rep in reports:
        if (
            rep["status"] < RESOLVED_STATUS_INDEX
            and cat_of(rep) == category
            and distance_m(lat, lng, rep["lat"], rep["lng"]) < DUP_RADIUS_M
        ):
            return rep
    return None


def status_color(status: int) -> str:
    """Return the map marker colour corresponding to a workflow status index."""
    if status >= RESOLVED_STATUS_INDEX:
        return "green"
    if status >= 1:
        return "orange"
    return "red"


def target_days(category: str, severity: str) -> int:
    """Calculate the target resolution window in days for a category and severity."""
    base = CATEGORIES.get(category, CATEGORIES["Other municipal issue"])
    return max(1, math.ceil(base * SEV_FACTOR.get(severity, 1.0)))


def human_days(n: int) -> str:
    """Format a day count into a readable duration string."""
    if n <= 14:
        return f"{n} day{'s' if n != 1 else ''}"
    return f"about {round(n / 7)} weeks"


def due_date(rep: Dict[str, Any]) -> date:
    """Compute or retrieve the target due date for a report."""
    if "due" in rep:
        return date.fromisoformat(rep["due"])
    try:
        created = datetime.fromisoformat(rep["created"]).date()
    except (KeyError, ValueError):
        created = get_local_now().date()
    return created + timedelta(days=target_days(cat_of(rep), rep.get("severity", "Medium")))


def days_left(rep: Dict[str, Any]) -> int:
    """Return days remaining until the report's due date (negative when overdue)."""
    return (due_date(rep) - get_local_now().date()).days


def is_overdue(rep: Dict[str, Any]) -> bool:
    """Return True if an open report is past its target date."""
    return rep["status"] < RESOLVED_STATUS_INDEX and days_left(rep) < 0


def deadline_text(rep: Dict[str, Any]) -> str:
    """Return a concise status string describing time remaining or overdue days."""
    if rep["status"] >= RESOLVED_STATUS_INDEX:
        return "Resolved"
    d = days_left(rep)
    if d > 1:
        return f"{d} days left"
    if d == 1:
        return "1 day left"
    if d == 0:
        return "due today"
    return f"overdue by {-d} day{'s' if d != -1 else ''}"


def fmt_date(d: date) -> str:
    """Format a date object as 'DD Mon YYYY'."""
    return d.strftime("%d %b %Y")


def format_when(val: str) -> str:
    """Format a stored timestamp string into 12-hour format (e.g., 12/10/2026, 06:08 PM)."""
    if not val:
        return "-"
    if "AM" in val or "PM" in val:
        return val
    try:
        dt = datetime.strptime(val, "%Y-%m-%d %H:%M")
        return dt.strftime("%d/%m/%Y, %I:%M %p")
    except Exception:
        return val


def mailto_link(report: Dict[str, Any], recipient: str) -> str:
    """Build a pre-filled mailto: URI for sending a formal complaint email."""
    auth_name = report.get("authority_name") or "Municipal Authority"
    body = (
        f"To: The Grievance Officer / Municipal Commissioner,\n"
        f"{auth_name}\n\n"
        f"Subject: Civic Complaint regarding {cat_of(report)} (Ref: {report['ref']})\n\n"
        f"Respected Sir/Madam,\n\n"
        f"I wish to lodge a formal civic complaint regarding the following issue in your jurisdiction:\n\n"
        f"• Complaint Reference: {report['ref']}\n"
        f"• Problem Category: {cat_of(report)}\n"
        f"• Severity: {report.get('severity', 'Medium')}\n"
        f"• Location / Address: {report.get('address') or '(Coordinates provided below)'}\n"
        f"• GPS Coordinates: {report['lat']:.5f}, {report['lng']:.5f}\n"
        f"• Date & Time Observed: {format_when(report.get('when', ''))}\n"
        f"• Reporter Contact: {report.get('contact') or 'Anonymous / Not provided'}\n\n"
        f"Additional Description / Notes:\n"
        f"{report.get('notes') or 'None provided.'}\n\n"
        f"Expected Resolution SLA: within {human_days(report.get('target_days', 7))}\n\n"
        f"Please inspect and resolve this problem at the earliest.\n\n"
        f"[Note: Please attach the complaint photo before sending this email.]"
    )
    subject = f"[{report['ref']}] {cat_of(report)} - Complaint to {auth_name}"
    return (
        f"mailto:{urllib.parse.quote(recipient)}"
        f"?subject={urllib.parse.quote(subject)}"
        f"&body={urllib.parse.quote(body)}"
    )
