"""Report submission tab for Civic-Connect."""

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import folium
import streamlit as st
from streamlit_folium import st_folium
from streamlit_geolocation import streamlit_geolocation

from civic_connect.config import CATEGORIES, CENTER, DUP_RADIUS_M, MAX_MB, SEVERITIES, get_local_now
from civic_connect.geocoding import forward_geocode, get_address_details, reverse_geocode_full
from civic_connect.municipalities import search_authorities
from civic_connect.services import (
    cat_of,
    due_date,
    find_duplicate,
    fmt_date,
    human_days,
    mailto_link,
    target_days,
)
from civic_connect.storage import new_ref, save_photo, save_reports
from civic_connect.ui.state import (
    apply_pin_location,
    detect_authority_for_pin,
    fill_address_from_pin,
    reset_report_form,
)
from civic_connect.ui.styles import (
    render_nearest_authority_card,
    render_submitted_authority_card,
)


def _render_submission_confirmation(report: Dict[str, Any], recipient: str) -> None:
    st.success(f"Report submitted. Your reference number is **{report['ref']}**. Save it to track progress.")
    st.info(
        f"Expected resolution: within **{human_days(report['target_days'])}** "
        f"(target date {fmt_date(due_date(report))}). This is a target for this type of problem, "
        "not a guarantee."
    )
    if recipient:
        auth_disp = report.get("authority_name") or "Municipal Authority"
        render_submitted_authority_card(auth_disp, recipient)
        st.markdown(f"[✉️ Email complaint to {auth_disp}]({mailto_link(report, recipient)})")
        st.caption(
            "Your email app opens with the formal complaint pre-filled for this municipal office. "
            "Attach the photo before sending."
        )
    else:
        st.info("No authority email was entered, so nothing has been sent.")

    if st.button("Report another problem."):
        reset_report_form()
        st.rerun()


def _handle_gps_location(fid: int) -> None:
    ss = st.session_state
    gps = streamlit_geolocation()
    g_lat, g_lng = gps.get("latitude"), gps.get("longitude")
    if g_lat is None or g_lng is None:
        return

    fix = (round(g_lat, 5), round(g_lng, 5))
    if ss.gps_last == fix:
        return

    ss.gps_last = fix
    addr, raw_details = reverse_geocode_full(g_lat, g_lng)
    if addr:
        ss[f"addr{fid}"] = addr
        acc = gps.get("accuracy")
        addr_msg = ("ok", addr + (f"  (accuracy about {acc:.0f} m)" if acc else ""))
    else:
        addr_msg = (
            "warn",
            f"Location found ({g_lat:.5f}, {g_lng:.5f}) but no street address could be "
            "looked up. Please type it in.",
        )

    apply_pin_location(
        g_lat,
        g_lng,
        raw_details,
        update_address=False,
        detected_pin=list(fix),
        addr_msg=addr_msg,
    )
    st.rerun()


def _render_location_section(reports: List[Dict[str, Any]], fid: int, category: str) -> str:
    ss = st.session_state
    st.markdown("**3. Location**")
    st.caption("Tap the target icon to use your current location. Your browser will ask for permission.")

    _handle_gps_location(fid)

    address = st.text_input("Address or landmark", key=f"addr{fid}")
    cleaned_addr = address.strip()
    if cleaned_addr and ss.pin is None and ss.get("last_typed_addr") != cleaned_addr:
        ss.last_typed_addr = cleaned_addr
        result = forward_geocode(cleaned_addr)
        if result:
            lat, lng, raw_details = result
            apply_pin_location(lat, lng, raw_details, update_address=False)
            st.rerun()

    if ss.addr_msg:
        kind, text = ss.addr_msg
        if kind == "ok":
            st.success(f"Detected address: {text}")
        else:
            st.warning(text)

    if ss.pin:
        st.button("Fill address from the pin on the map", on_click=fill_address_from_pin)
    st.caption("Or click the map to drop a pin, or enter coordinates below.")

    picker_map = folium.Map(location=ss.pin or CENTER, zoom_start=13 if not ss.pin else 16)
    for rep in reports:
        folium.CircleMarker(
            [rep["lat"], rep["lng"]], radius=5, color="gray", fill=True, fill_opacity=0.7
        ).add_to(picker_map)
    if ss.pin:
        folium.Marker(ss.pin, icon=folium.Icon(color="blue")).add_to(picker_map)

    out = st_folium(
        picker_map,
        height=360,
        use_container_width=True,
        returned_objects=["last_clicked"],
        key=f"pick{fid}",
    )
    click = out.get("last_clicked") if out else None
    if click:
        new_pin = [click["lat"], click["lng"]]
        if ss.pin != new_pin:
            apply_pin_location(click["lat"], click["lng"])
            st.rerun()

    c1, c2 = st.columns(2)
    lat_in = c1.number_input(
        "Latitude",
        value=float(ss.pin[0]) if ss.pin else 0.0,
        format="%.5f",
        key=f"lat{fid}_{ss.pin}",
    )
    lng_in = c2.number_input(
        "Longitude",
        value=float(ss.pin[1]) if ss.pin else 0.0,
        format="%.5f",
        key=f"lng{fid}_{ss.pin}",
    )
    if (
        (lat_in or lng_in)
        and ss.pin != [lat_in, lng_in]
        and -90 <= lat_in <= 90
        and -180 <= lng_in <= 180
    ):
        apply_pin_location(lat_in, lng_in)
        st.rerun()

    if ss.pin:
        dup = find_duplicate(reports, *ss.pin, category)
        if dup:
            st.warning(
                f"A similar report **{dup['ref']}** ({cat_of(dup)}) already exists within "
                f"{DUP_RADIUS_M} m ({dup.get('votes', 0)} upvotes)."
            )
            if st.button("Upvote it instead"):
                for rep in reports:
                    if rep["ref"] == dup["ref"]:
                        rep["votes"] = rep.get("votes", 0) + 1
                save_reports(reports)
                st.success("Thanks, your upvote was added.")

    return address


def _render_authority_section(fid: int) -> Tuple[Optional[Dict[str, Any]], str, str]:
    ss = st.session_state
    has_location = ss.pin is not None
    curr_auth: Optional[Dict[str, Any]] = None

    if has_location:
        if ss.nearest_auth is None or ss.get("last_detected_pin") != ss.pin:
            raw_details = get_address_details(*ss.pin)
            detect_authority_for_pin(ss.pin[0], ss.pin[1], raw_details)
        curr_auth = ss.nearest_auth

    st.markdown("**5. Municipal Authority & Contact**")
    if curr_auth:
        render_nearest_authority_card(curr_auth)

        col_redetect, col_search = st.columns([1, 1])
        if col_redetect.button("🔄 Re-detect nearest office", key=f"redetect_{fid}", use_container_width=True):
            raw = get_address_details(*ss.pin)
            detect_authority_for_pin(ss.pin[0], ss.pin[1], raw)
            st.rerun()

        with col_search.expander("🏛️ Choose other civic body", expanded=False):
            st.caption("Select from major municipal authorities across India:")
            search_txt = st.text_input("Filter by city / authority", key=f"auth_search_{fid}")
            for m_auth in search_authorities(search_txt, limit=6):
                btn_c1, btn_c2 = st.columns([3, 1])
                btn_c1.markdown(f"**{m_auth['name']}**  \n`{m_auth['email']}`")
                if btn_c2.button("Select", key=f"btn_sel_{m_auth['short']}_{fid}"):
                    ss.nearest_auth = m_auth
                    ss[f"auth{fid}"] = m_auth["email"]
                    st.rerun()

        if curr_auth.get("alt_emails"):
            with st.expander("Show alternative department emails for this authority", expanded=False):
                st.caption(f"Other official emails for {curr_auth['name']}:")
                for alt_e in curr_auth["alt_emails"]:
                    clean_alt = alt_e.split(" ")[0]
                    alt_c1, alt_c2 = st.columns([3, 1])
                    alt_c1.code(alt_e)
                    if alt_c2.button("Use this", key=f"use_alt_{clean_alt}_{fid}"):
                        ss[f"auth{fid}"] = clean_alt
                        st.rerun()
    else:
        st.info(
            "📍 Select or enter your location in step 3 above (via GPS, map pin, or address) "
            "to automatically determine the nearest municipal office email."
        )

    e1, e2 = st.columns(2)
    authority = e1.text_input(
        "Authority email",
        placeholder="Auto-detected once location is selected" if not has_location else "municipal complaint email",
        key=f"auth{fid}",
        help="Auto-filled with the nearest municipality office email once location is provided. You can also edit it manually.",
    )
    contact = e2.text_input("Your email or phone", key=f"cont{fid}")
    return curr_auth, authority, contact


def _validate_submission(
    has_pin: bool,
    address: str,
    photo: Any,
    when: datetime,
    authority: str,
) -> List[str]:
    errors = []
    if not has_pin and not address.strip():
        errors.append("Please provide the location and time before submitting your report.")
    if photo is None:
        errors.append("A photo is required.")
    elif photo.size > MAX_MB * 1024 * 1024:
        errors.append(f"Photo must be under {MAX_MB} MB.")
    if when > get_local_now() + timedelta(minutes=2):
        errors.append("Time cannot be in the future.")
    if authority and "@" not in authority:
        errors.append("Authority email looks invalid.")
    return list(dict.fromkeys(errors))


def render_report_tab(reports: List[Dict[str, Any]]) -> None:
    """Render the civic issue reporting tab."""
    ss = st.session_state
    if ss.last:
        report, recipient = ss.last
        _render_submission_confirmation(report, recipient)
        return

    fid = ss.form_id
    st.subheader("Report a problem")
    st.caption("Potholes, garbage, streetlights, drainage and other civic issues. About a minute.")

    category = st.selectbox("1. What is the problem?", list(CATEGORIES), key=f"cat{fid}")
    photo = st.file_uploader("2. Photo", type=["jpg", "jpeg", "png", "webp"], key=f"photo{fid}")
    if photo:
        st.image(photo, width=260)

    address = _render_location_section(reports, fid, category)

    st.markdown("**4. Date and time**")
    d1, d2, d3 = st.columns([2, 2, 2])
    curr_dt = get_local_now()
    today = curr_dt.date()
    when_date = d1.date_input("Date", value=today, max_value=today, format="DD/MM/YYYY", key=f"date{fid}")
    when_time = d2.time_input(
        "Time",
        value=curr_dt.time().replace(second=0, microsecond=0),
        format="12h",
        key=f"time{fid}",
    )
    severity = d3.selectbox("Severity", SEVERITIES, index=1, key=f"sev{fid}")

    est = target_days(category, severity)
    st.info(
        f"Expected resolution for this problem: within **{human_days(est)}** "
        f"(target date {fmt_date(today + timedelta(days=est))}). "
        "This is a target, not a guarantee."
    )

    notes = st.text_area("Notes (optional)", key=f"notes{fid}", height=70)
    curr_auth, authority, contact = _render_authority_section(fid)

    if st.button("Submit report", type="primary", use_container_width=True):
        when = datetime.combine(when_date, when_time)
        errors = _validate_submission(ss.pin is not None, address, photo, when, authority)
        if errors:
            for err in errors:
                st.error(err)
            return

        ref = new_ref(reports)
        try:
            photo_path = save_photo(photo, ref)
        except Exception:
            st.error("Could not read this image. Try a JPEG or PNG.")
            st.stop()

        lat, lng = ss.pin if ss.pin else CENTER
        now = get_local_now()
        auth_name = curr_auth.get("name") if curr_auth else "Municipal Authority"
        record = {
            "ref": ref,
            "category": category,
            "lat": lat,
            "lng": lng,
            "pinned": ss.pin is not None,
            "address": address.strip(),
            "when": when.strftime("%d/%m/%Y, %I:%M %p"),
            "severity": severity,
            "notes": notes.strip(),
            "contact": contact.strip(),
            "authority_name": auth_name,
            "authority_email": authority.strip(),
            "photo": photo_path,
            "status": 0,
            "votes": 0,
            "created": now.isoformat(timespec="seconds"),
            "target_days": est,
            "due": (now.date() + timedelta(days=est)).isoformat(),
        }
        reports.append(record)
        save_reports(reports)
        ss.last = (record, authority.strip())
        st.rerun()
