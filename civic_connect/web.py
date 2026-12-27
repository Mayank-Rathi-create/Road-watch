"""Starlette web application and JSON API for Civic-Connect."""

import io
import os
import threading
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.templating import Jinja2Templates

from civic_connect.config import (
    ASSETS_DIR,
    CATEGORIES,
    CENTER,
    DUP_RADIUS_M,
    MAX_MB,
    RESOLVED_STATUS_INDEX,
    SEVERITIES,
    SEV_FACTOR,
    STATUSES,
    UPLOADS_DIR,
    get_local_now,
)
from civic_connect.geocoding import (
    forward_geocode,
    get_address_details,
    reverse_geocode_full,
)
from civic_connect.municipalities import find_nearest_municipality, search_authorities
from civic_connect.services import (
    cat_of,
    deadline_text,
    due_date,
    find_duplicate,
    fmt_date,
    format_when,
    human_days,
    is_overdue,
    mailto_link,
    status_color,
    target_days,
)
from civic_connect.storage import load_reports, new_ref, save_photo, save_reports

_PKG_DIR = Path(__file__).resolve().parent
_TEMPLATES_DIR = _PKG_DIR / "templates"
_STATIC_DIR = _PKG_DIR / "static"

templates = Jinja2Templates(directory=str(_TEMPLATES_DIR))
_data_lock = threading.Lock()


def _photo_url(rep: Dict[str, Any]) -> Optional[str]:
    photo_raw = rep.get("photo")
    if not photo_raw:
        return None
    photo_path = Path(photo_raw)
    if photo_path.exists():
        return f"/uploads/{photo_path.name}"
    fallback = UPLOADS_DIR / photo_path.name
    if fallback.exists():
        return f"/uploads/{fallback.name}"
    return None


def _serialize_report(rep: Dict[str, Any]) -> Dict[str, Any]:
    """Attach computed display fields so templates and frontend stay simple."""
    status_idx = int(rep.get("status", 0))
    status_idx = max(0, min(status_idx, len(STATUSES) - 1))
    due = due_date(rep)
    total_days = rep.get("target_days") or target_days(cat_of(rep), rep.get("severity", "Medium"))

    resolved_on = rep.get("resolved_on")
    resolved_on_fmt = None
    days_after_due = None
    if resolved_on:
        try:
            done_date = date.fromisoformat(resolved_on)
            resolved_on_fmt = fmt_date(done_date)
            days_after_due = (done_date - due).days
        except ValueError:
            pass

    return {
        "ref": rep["ref"],
        "category": cat_of(rep),
        "lat": rep["lat"],
        "lng": rep["lng"],
        "pinned": rep.get("pinned", True),
        "address": rep.get("address", ""),
        "when": rep.get("when", ""),
        "when_formatted": format_when(rep.get("when", "")),
        "severity": rep.get("severity", "Medium"),
        "notes": rep.get("notes", ""),
        "contact": rep.get("contact", ""),
        "authority_name": rep.get("authority_name", ""),
        "authority_email": rep.get("authority_email", ""),
        "status": status_idx,
        "status_label": STATUSES[status_idx],
        "status_color": status_color(status_idx),
        "votes": rep.get("votes", 0),
        "created": rep.get("created", ""),
        "target_days": total_days,
        "target_human": human_days(total_days),
        "due": due.isoformat(),
        "due_fmt": fmt_date(due),
        "deadline_text": deadline_text(rep),
        "is_overdue": is_overdue(rep),
        "photo_url": _photo_url(rep),
        "resolved_on": resolved_on,
        "resolved_on_fmt": resolved_on_fmt,
        "days_after_due": days_after_due,
    }


def _compute_stats(reports: List[Dict[str, Any]]) -> Dict[str, int]:
    resolved = sum(1 for r in reports if r["status"] >= RESOLVED_STATUS_INDEX)
    overdue = sum(1 for r in reports if is_overdue(r))
    return {
        "total": len(reports),
        "open": len(reports) - resolved,
        "overdue": overdue,
        "resolved": resolved,
    }


async def index(request: Request) -> Response:
    now = get_local_now()
    client_config = {
        "categories": CATEGORIES,
        "sevFactor": SEV_FACTOR,
        "severities": SEVERITIES,
        "statuses": STATUSES,
        "resolvedIndex": RESOLVED_STATUS_INDEX,
        "center": CENTER,
        "dupRadiusM": DUP_RADIUS_M,
        "maxMb": MAX_MB,
        "todayIso": now.date().isoformat(),
        "currentTime": now.strftime("%H:%M"),
    }
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "config": client_config,
            "categories": list(CATEGORIES.keys()),
            "severities": SEVERITIES,
            "statuses": STATUSES,
            "today_iso": now.date().isoformat(),
            "current_time": now.strftime("%H:%M"),
        },
    )


async def list_reports(request: Request) -> JSONResponse:
    category = request.query_params.get("category", "").strip()
    reports = load_reports()
    if category and category != "All problems":
        reports = [r for r in reports if cat_of(r) == category]

    return JSONResponse(
        {
            "reports": [_serialize_report(r) for r in reports],
            "stats": _compute_stats(reports),
        }
    )


async def get_report(request: Request) -> JSONResponse:
    ref = request.path_params["ref"].strip().upper()
    reports = load_reports()
    rep = next((r for r in reports if r["ref"] == ref), None)
    if rep is None:
        return JSONResponse({"error": "No report found with that reference on this machine."}, status_code=404)
    return JSONResponse({"report": _serialize_report(rep)})


async def check_duplicate(request: Request) -> JSONResponse:
    category = request.query_params.get("category", "")
    try:
        lat = float(request.query_params["lat"])
        lng = float(request.query_params["lng"])
    except (KeyError, ValueError):
        return JSONResponse({"error": "Valid lat and lng are required."}, status_code=400)

    reports = load_reports()
    dup = find_duplicate(reports, lat, lng, category)
    return JSONResponse({"duplicate": _serialize_report(dup) if dup else None})


async def upvote_report(request: Request) -> JSONResponse:
    ref = request.path_params["ref"].strip().upper()
    with _data_lock:
        reports = load_reports()
        target = next((r for r in reports if r["ref"] == ref), None)
        if target is None:
            return JSONResponse({"error": "Report not found."}, status_code=404)
        target["votes"] = target.get("votes", 0) + 1
        save_reports(reports)
    return JSONResponse({"report": _serialize_report(target), "message": "Thanks, your upvote was added."})


async def advance_report(request: Request) -> JSONResponse:
    ref = request.path_params["ref"].strip().upper()
    with _data_lock:
        reports = load_reports()
        target = next((r for r in reports if r["ref"] == ref), None)
        if target is None:
            return JSONResponse({"error": "Report not found."}, status_code=404)
        if target["status"] < RESOLVED_STATUS_INDEX:
            target["status"] += 1
            if target["status"] >= RESOLVED_STATUS_INDEX:
                target["resolved_on"] = get_local_now().date().isoformat()
            save_reports(reports)
    return JSONResponse({"report": _serialize_report(target)})


async def reverse_geocode_endpoint(request: Request) -> JSONResponse:
    try:
        lat = float(request.query_params["lat"])
        lng = float(request.query_params["lng"])
    except (KeyError, ValueError):
        return JSONResponse({"error": "Valid lat and lng are required."}, status_code=400)

    address, raw_details = reverse_geocode_full(lat, lng)
    authority = find_nearest_municipality(lat, lng, raw_details)
    return JSONResponse(
        {
            "address": address,
            "raw_details": raw_details,
            "authority": authority,
        }
    )


async def nearest_authority_endpoint(request: Request) -> JSONResponse:
    try:
        lat = float(request.query_params["lat"])
        lng = float(request.query_params["lng"])
    except (KeyError, ValueError):
        return JSONResponse({"error": "Valid lat and lng are required."}, status_code=400)

    raw_details = get_address_details(lat, lng)
    authority = find_nearest_municipality(lat, lng, raw_details)
    return JSONResponse({"authority": authority})


async def forward_geocode_endpoint(request: Request) -> JSONResponse:
    query = request.query_params.get("q", "").strip()
    if not query:
        return JSONResponse({"error": "Query is required."}, status_code=400)

    result = forward_geocode(query)
    if result is None:
        return JSONResponse({"found": False}, status_code=404)

    lat, lng, raw_details = result
    authority = find_nearest_municipality(lat, lng, raw_details)
    return JSONResponse(
        {
            "found": True,
            "lat": lat,
            "lng": lng,
            "raw_details": raw_details,
            "authority": authority,
        }
    )


async def search_authorities_endpoint(request: Request) -> JSONResponse:
    query = request.query_params.get("q", "")
    try:
        limit = max(1, min(int(request.query_params.get("limit", "6")), 50))
    except ValueError:
        limit = 6
    return JSONResponse({"authorities": search_authorities(query, limit=limit)})


def _parse_float(raw: Any) -> Optional[float]:
    if raw is None or str(raw).strip() == "":
        return None
    try:
        return float(raw)
    except ValueError:
        return None


async def create_report(request: Request) -> JSONResponse:
    form = await request.form()

    category = str(form.get("category", "")).strip()
    if category not in CATEGORIES:
        category = next(iter(CATEGORIES))

    severity = str(form.get("severity", "Medium")).strip()
    if severity not in SEV_FACTOR:
        severity = "Medium"

    address = str(form.get("address", "")).strip()
    notes = str(form.get("notes", "")).strip()
    contact = str(form.get("contact", "")).strip()
    authority_email = str(form.get("authority_email", "")).strip()
    authority_name = str(form.get("authority_name", "")).strip() or "Municipal Authority"
    pinned = str(form.get("pinned", "false")).lower() == "true"

    lat_val = _parse_float(form.get("lat"))
    lng_val = _parse_float(form.get("lng"))
    has_pin = pinned and lat_val is not None and lng_val is not None

    date_str = str(form.get("date", "")).strip()
    time_str = str(form.get("time", "")).strip()
    photo = form.get("photo")

    errors: List[str] = []
    if not has_pin and not address:
        errors.append("Please provide the location and time before submitting your report.")

    photo_bytes: Optional[bytes] = None
    if photo is None or not hasattr(photo, "read"):
        errors.append("A photo is required.")
    else:
        photo_bytes = await photo.read()
        if not photo_bytes:
            errors.append("A photo is required.")
        elif len(photo_bytes) > MAX_MB * 1024 * 1024:
            errors.append(f"Photo must be under {MAX_MB} MB.")

    when: Optional[datetime] = None
    try:
        when_date = date.fromisoformat(date_str)
        when_time = datetime.strptime(time_str, "%H:%M").time()
        when = datetime.combine(when_date, when_time)
    except ValueError:
        errors.append("Please provide a valid date and time.")

    if when is not None and when > get_local_now() + timedelta(minutes=2):
        errors.append("Time cannot be in the future.")

    if authority_email and "@" not in authority_email:
        errors.append("Authority email looks invalid.")

    if errors:
        return JSONResponse({"errors": list(dict.fromkeys(errors))}, status_code=400)

    assert photo_bytes is not None and when is not None
    est = target_days(category, severity)
    lat, lng = (lat_val, lng_val) if has_pin else (CENTER[0], CENTER[1])

    with _data_lock:
        reports = load_reports()
        ref = new_ref(reports)
        try:
            photo_path = save_photo(io.BytesIO(photo_bytes), ref)
        except Exception:
            return JSONResponse({"errors": ["Could not read this image. Try a JPEG or PNG."]}, status_code=400)

        now = get_local_now()
        record = {
            "ref": ref,
            "category": category,
            "lat": lat,
            "lng": lng,
            "pinned": has_pin,
            "address": address,
            "when": when.strftime("%d/%m/%Y, %I:%M %p"),
            "severity": severity,
            "notes": notes,
            "contact": contact,
            "authority_name": authority_name,
            "authority_email": authority_email,
            "photo": photo_path,
            "status": 0,
            "votes": 0,
            "created": now.isoformat(timespec="seconds"),
            "target_days": est,
            "due": (now.date() + timedelta(days=est)).isoformat(),
        }
        reports.append(record)
        save_reports(reports)

    link = mailto_link(record, authority_email) if authority_email else ""
    return JSONResponse(
        {
            "report": _serialize_report(record),
            "mailto_link": link,
        },
        status_code=201,
    )


async def serve_upload(request: Request) -> Response:
    filename = Path(request.path_params["filename"]).name
    target = (UPLOADS_DIR / filename).resolve()
    uploads_root = UPLOADS_DIR.resolve()
    if uploads_root not in target.parents or not target.is_file():
        return JSONResponse({"error": "Image not found."}, status_code=404)
    return FileResponse(str(target))


def create_app() -> Starlette:
    routes = [
        Route("/", index, methods=["GET"]),
        Route("/api/reports", list_reports, methods=["GET"]),
        Route("/api/reports", create_report, methods=["POST"]),
        Route("/api/reports/{ref}", get_report, methods=["GET"]),
        Route("/api/reports/{ref}/upvote", upvote_report, methods=["POST"]),
        Route("/api/reports/{ref}/advance", advance_report, methods=["POST"]),
        Route("/api/duplicate", check_duplicate, methods=["GET"]),
        Route("/api/reverse-geocode", reverse_geocode_endpoint, methods=["GET"]),
        Route("/api/geocode", forward_geocode_endpoint, methods=["GET"]),
        Route("/api/authorities", search_authorities_endpoint, methods=["GET"]),
        Route("/api/authority-nearest", nearest_authority_endpoint, methods=["GET"]),
        Route("/uploads/{filename}", serve_upload, methods=["GET"]),
        Mount("/static", app=StaticFiles(directory=str(_STATIC_DIR)), name="static"),
        Mount("/assets", app=StaticFiles(directory=str(ASSETS_DIR)), name="assets"),
    ]
    return Starlette(debug=False, routes=routes)


def run_server() -> None:
    import uvicorn

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8501"))
    uvicorn.run("civic_connect.web:create_app", factory=True, host=host, port=port, reload=False)
