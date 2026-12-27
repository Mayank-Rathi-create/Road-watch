"""Local JSON report storage and photo sanitization."""

import json
import random
from typing import Any, Dict, List

from PIL import Image, ImageOps

from civic_connect.config import DATA_FILE, UPLOADS_DIR, get_local_now


def load_reports() -> List[Dict[str, Any]]:
    """Load saved reports from JSON storage, returning an empty list if absent/corrupt."""
    try:
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_reports(reports: List[Dict[str, Any]]) -> None:
    """Persist reports list to JSON storage."""
    DATA_FILE.write_text(json.dumps(reports, indent=2), encoding="utf-8")


def new_ref(reports: List[Dict[str, Any]]) -> str:
    """Generate a unique complaint reference ID (e.g., CC-2026-123456)."""
    used = {r["ref"] for r in reports}
    year = get_local_now().year
    while True:
        ref = f"CC-{year}-{random.randint(100000, 999999)}"
        if ref not in used:
            return ref


def save_photo(uploaded: Any, ref: str) -> str:
    """Re-encode as a resized JPEG; this also strips EXIF (incl. GPS) metadata."""
    UPLOADS_DIR.mkdir(exist_ok=True)
    img = Image.open(uploaded)
    img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((1000, 1000))
    path = UPLOADS_DIR / f"{ref}.jpg"
    img.save(path, "JPEG", quality=70)
    return str(path)
