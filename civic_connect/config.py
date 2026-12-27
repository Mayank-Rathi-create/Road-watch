"""Configuration, paths, and domain constants for Civic-Connect."""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

# Project paths (resolved relative to repository root)
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = BASE_DIR / "reports.json"
UPLOADS_DIR = BASE_DIR / "uploads"
ASSETS_DIR = BASE_DIR / "assets"
BACKGROUND_IMAGE = ASSETS_DIR / "background.png"
UPLOADS_DIR.mkdir(exist_ok=True)

# Workflow statuses
STATUSES = ["Submitted", "Acknowledged", "Assigned", "In progress", "Resolved"]
RESOLVED_STATUS_INDEX = 4

# Environment-configurable settings (with safe defaults)
DEFAULT_LAT = float(os.getenv("DEFAULT_LATITUDE", "12.9716"))  # Bengaluru default
DEFAULT_LNG = float(os.getenv("DEFAULT_LONGITUDE", "77.5946"))
CENTER = [DEFAULT_LAT, DEFAULT_LNG]
DUP_RADIUS_M = int(os.getenv("DUP_RADIUS_M", "20"))
MAX_MB = int(os.getenv("MAX_UPLOAD_SIZE_MB", "10"))
NOMINATIM_UA = os.getenv("NOMINATIM_USER_AGENT", "civic-connect-demo")
DEFAULT_AUTH_EMAIL = os.getenv("DEFAULT_AUTHORITY_EMAIL", "")
APP_TIMEZONE = os.getenv("APP_TIMEZONE", "Asia/Kolkata")

# Problem type -> target days to resolve a "Medium" severity report.
# Placeholder demo SLAs; replace with official municipal timelines for production.
CATEGORIES = {
    "Pothole / road damage": 7,
    "Garbage / waste collection": 3,
    "Streetlight not working": 5,
    "Drainage / sewage blockage": 5,
    "Water supply / leakage": 3,
    "Fallen tree / branch": 2,
    "Footpath / public property damage": 14,
    "Other municipal issue": 14,
}

# Severity multiplier applied to base target days.
SEV_FACTOR = {"Small": 1.5, "Medium": 1.0, "Dangerous": 0.5}
SEVERITIES = list(SEV_FACTOR.keys())
LEGACY_CATEGORY = "Pothole / road damage"  # reports saved before categories existed


def get_local_now() -> datetime:
    """
    Return the current local datetime, honoring APP_TIMEZONE (default: Asia/Kolkata).
    Returns a naive datetime for compatibility with Streamlit date & time pickers.
    """
    try:
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo(APP_TIMEZONE)).replace(tzinfo=None)
    except Exception:
        pass

    if APP_TIMEZONE in ("Asia/Kolkata", "Asia/Calcutta", "IST", "Asia/Colombo", ""):
        ist = timezone(timedelta(hours=5, minutes=30))
        return datetime.now(ist).replace(tzinfo=None)

    return datetime.now()
