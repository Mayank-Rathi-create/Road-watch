(() => {
  const CFG = window.CIVIC_CONFIG;

  const state = {
    pin: null, // [lat, lng] | null
    nearestAuth: null,
    lastDetectedPin: null,
    lastTypedAddr: null,
    selectedPhoto: null,
    photoObjectUrl: null,
    activeDuplicateRef: null,
    pickerMap: null,
    pickerPinMarker: null,
    pickerReportLayer: null,
    overviewMap: null,
    overviewLayer: null,
    allReports: [],
  };

  // ---------- Helpers ----------
  const $ = (id) => document.getElementById(id);

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function targetDays(category, severity) {
    const base = CFG.categories[category] ?? CFG.categories["Other municipal issue"] ?? 7;
    const factor = CFG.sevFactor[severity] ?? 1.0;
    return Math.max(1, Math.ceil(base * factor));
  }

  function humanDays(n) {
    if (n <= 14) return `${n} day${n !== 1 ? "s" : ""}`;
    return `about ${Math.round(n / 7)} weeks`;
  }

  function formatDateFromIsoOffset(isoDate, addDays) {
    const [y, m, d] = isoDate.split("-").map(Number);
    const dt = new Date(Date.UTC(y, m - 1, d + addDays));
    const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    const dd = String(dt.getUTCDate()).padStart(2, "0");
    return `${dd} ${months[dt.getUTCMonth()]} ${dt.getUTCFullYear()}`;
  }

  function pinMatches(a, b) {
    if (!a || !b) return false;
    return Math.abs(a[0] - b[0]) < 1e-6 && Math.abs(a[1] - b[1]) < 1e-6;
  }

  function coloredIcon(color) {
    const fill = color === "green" ? "#21c354" : color === "orange" ? "#f59e0b" : color === "blue" ? "#3b82f6" : "#ef4444";
    const svg = encodeURIComponent(
      `<svg xmlns="http://www.w3.org/2000/svg" width="26" height="40" viewBox="0 0 26 40">
        <path d="M13 0C5.8 0 0 5.8 0 13c0 9.6 13 27 13 27s13-17.4 13-27C26 5.8 20.2 0 13 0z" fill="${fill}" stroke="#111827" stroke-width="1.5"/>
        <circle cx="13" cy="13" r="5" fill="#ffffff"/>
      </svg>`
    );
    return L.icon({
      iconUrl: `data:image/svg+xml,${svg}`,
      iconSize: [26, 40],
      iconAnchor: [13, 40],
      popupAnchor: [0, -34],
    });
  }

  function setAddrMessage(kind, text) {
    const el = $("addr-msg");
    if (!kind || !text) {
      el.className = "alert hidden";
      el.textContent = "";
      return;
    }
    el.className = `alert ${kind === "ok" ? "alert-success" : "alert-warning"}`;
    el.textContent = kind === "ok" ? `Detected address: ${text}` : text;
  }

  // ---------- Tabs ----------
  function switchTab(tabName) {
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      const active = btn.dataset.tab === tabName;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });
    document.querySelectorAll(".tab-panel").forEach((panel) => {
      panel.classList.toggle("active", panel.id === `tab-${tabName}`);
    });

    if (tabName === "report" && state.pickerMap) {
      setTimeout(() => state.pickerMap.invalidateSize(), 50);
    }
    if (tabName === "map") {
      ensureOverviewMap();
      setTimeout(() => state.overviewMap.invalidateSize(), 50);
      loadMapTab();
    }
  }

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  // ---------- SLA Banner ----------
  function updateSlaBanner() {
    const cat = $("category-select").value;
    const sev = $("severity-select").value;
    const est = targetDays(cat, sev);
    const dueText = formatDateFromIsoOffset(CFG.todayIso, est);
    $("sla-banner").innerHTML =
      `Expected resolution for this problem: within <strong>${escapeHtml(humanDays(est))}</strong> ` +
      `(target date ${escapeHtml(dueText)}). This is a target, not a guarantee.`;
  }

  $("category-select").addEventListener("change", () => {
    updateSlaBanner();
    checkDuplicate();
  });
  $("severity-select").addEventListener("change", updateSlaBanner);

  // ---------- Photo Upload ----------
  function setPhotoFile(file) {
    const errBox = $("form-errors");
    if (!file) {
      state.selectedPhoto = null;
      if (state.photoObjectUrl) {
        URL.revokeObjectURL(state.photoObjectUrl);
        state.photoObjectUrl = null;
      }
      $("photo-input").value = "";
      $("photo-file-info").classList.add("hidden");
      $("photo-preview-wrap").classList.add("hidden");
      return;
    }

    state.selectedPhoto = file;
    $("photo-file-name").textContent = `${file.name} (${(file.size / 1024 / 1024).toFixed(2)} MB)`;
    $("photo-file-info").classList.remove("hidden");

    if (state.photoObjectUrl) URL.revokeObjectURL(state.photoObjectUrl);
    state.photoObjectUrl = URL.createObjectURL(file);
    $("photo-preview").src = state.photoObjectUrl;
    $("photo-preview-wrap").classList.remove("hidden");
    if (errBox.textContent.includes("photo")) errBox.innerHTML = "";
  }

  $("photo-input").addEventListener("change", (e) => {
    setPhotoFile(e.target.files?.[0] ?? null);
  });
  $("btn-clear-photo").addEventListener("click", () => setPhotoFile(null));

  const uploadBox = $("upload-box");
  ["dragenter", "dragover"].forEach((evt) =>
    uploadBox.addEventListener(evt, (e) => {
      e.preventDefault();
      uploadBox.classList.add("dragover");
    })
  );
  ["dragleave", "drop"].forEach((evt) =>
    uploadBox.addEventListener(evt, (e) => {
      e.preventDefault();
      uploadBox.classList.remove("dragover");
    })
  );
  uploadBox.addEventListener("drop", (e) => {
    const file = e.dataTransfer?.files?.[0];
    if (file) setPhotoFile(file);
  });

  // ---------- Picker Map ----------
  function ensurePickerMap() {
    if (state.pickerMap) return;
    state.pickerMap = L.map("picker-map").setView(CFG.center, 13);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(state.pickerMap);
    state.pickerReportLayer = L.layerGroup().addTo(state.pickerMap);

    state.pickerMap.on("click", (e) => {
      applyPinLocation(e.latlng.lat, e.latlng.lng, { updateAddress: true });
    });

    refreshPickerReports();
  }

  async function refreshPickerReports() {
    try {
      const resp = await fetch("/api/reports");
      if (!resp.ok) return;
      const data = await resp.json();
      state.allReports = data.reports || [];
      if (!state.pickerReportLayer) return;
      state.pickerReportLayer.clearLayers();
      state.allReports.forEach((rep) => {
        L.circleMarker([rep.lat, rep.lng], {
          radius: 5,
          color: "gray",
          fillColor: "gray",
          fillOpacity: 0.7,
        }).addTo(state.pickerReportLayer);
      });
    } catch (_) {
      // Ignore transient load failures
    }
  }

  function renderPinOnMap() {
    if (!state.pickerMap) return;
    if (state.pickerPinMarker) {
      state.pickerMap.removeLayer(state.pickerPinMarker);
      state.pickerPinMarker = null;
    }
    if (state.pin) {
      state.pickerPinMarker = L.marker(state.pin, { icon: coloredIcon("blue") }).addTo(state.pickerMap);
      state.pickerMap.setView(state.pin, Math.max(state.pickerMap.getZoom(), 16));
    } else {
      state.pickerMap.setView(CFG.center, 13);
    }
  }

  function syncCoordInputs() {
    if (state.pin) {
      $("lat-input").value = state.pin[0].toFixed(5);
      $("lng-input").value = state.pin[1].toFixed(5);
      $("fill-addr-wrap").classList.remove("hidden");
      $("authority-email-input").placeholder = "municipal complaint email";
    } else {
      $("lat-input").value = "0.00000";
      $("lng-input").value = "0.00000";
      $("fill-addr-wrap").classList.add("hidden");
      $("authority-email-input").placeholder = "Auto-detected once location is selected";
    }
  }

  // ---------- Authority UI ----------
  function renderAuthorityUI(auth) {
    state.nearestAuth = auth;
    if (!auth) {
      $("auth-empty-info").classList.remove("hidden");
      $("auth-detected-wrap").classList.add("hidden");
      return;
    }

    $("auth-empty-info").classList.add("hidden");
    $("auth-detected-wrap").classList.remove("hidden");

    const badge = auth.distance_km != null ? `~${auth.distance_km} km away` : "detected";
    $("auth-card-container").innerHTML = `
      <div class="auth-card-nearest">
        <div class="auth-card-top">
          <div>
            <span class="auth-label">🏛️ Nearest Municipal Office:</span>
            <span class="auth-name">${escapeHtml(auth.name)}</span>
            <span class="auth-badge">${escapeHtml(badge)}</span>
          </div>
          <div class="auth-helpline">📞 Helpline: <b>${escapeHtml(auth.helpline || "1533")}</b></div>
        </div>
        <div class="auth-inbox">
          Official complaint inbox: <span class="auth-inbox-code">${escapeHtml(auth.email)}</span>
        </div>
      </div>
    `;

    const altExpander = $("alt-emails-expander");
    const altEmails = auth.alt_emails || [];
    if (altEmails.length) {
      altExpander.classList.remove("hidden");
      $("alt-emails-caption").textContent = `Other official emails for ${auth.name}:`;
      $("alt-emails-list").innerHTML = altEmails
        .map((alt) => {
          const clean = alt.split(" ")[0];
          return `
            <div class="alt-email-item">
              <code>${escapeHtml(alt)}</code>
              <button type="button" class="btn btn-secondary btn-compact" data-use-email="${escapeHtml(clean)}">Use this</button>
            </div>
          `;
        })
        .join("");

      $("alt-emails-list")
        .querySelectorAll("[data-use-email]")
        .forEach((btn) => {
          btn.addEventListener("click", () => {
            $("authority-email-input").value = btn.dataset.useEmail;
          });
        });
    } else {
      altExpander.classList.add("hidden");
    }
  }

  async function loadAuthoritySearch(query) {
    try {
      const resp = await fetch(`/api/authorities?q=${encodeURIComponent(query)}&limit=6`);
      if (!resp.ok) return;
      const data = await resp.json();
      const items = data.authorities || [];
      $("auth-search-results").innerHTML = items
        .map(
          (m, idx) => `
          <div class="auth-search-item">
            <div class="auth-search-meta">
              <strong>${escapeHtml(m.name)}</strong>
              <code>${escapeHtml(m.email)}</code>
            </div>
            <button type="button" class="btn btn-secondary btn-compact" data-pick-auth="${idx}">Select</button>
          </div>
        `
        )
        .join("");

      $("auth-search-results")
        .querySelectorAll("[data-pick-auth]")
        .forEach((btn) => {
          btn.addEventListener("click", () => {
            const picked = items[Number(btn.dataset.pickAuth)];
            if (picked) {
              renderAuthorityUI(picked);
              $("authority-email-input").value = picked.email;
              $("choose-auth-expander").open = false;
            }
          });
        });
    } catch (_) {
      // Ignore search failure
    }
  }

  $("choose-auth-expander").addEventListener("toggle", () => {
    if ($("choose-auth-expander").open) {
      loadAuthoritySearch($("auth-search-input").value.trim());
    }
  });
  let searchTimer = null;
  $("auth-search-input").addEventListener("input", (e) => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => loadAuthoritySearch(e.target.value.trim()), 180);
  });

  $("btn-redetect").addEventListener("click", async () => {
    if (!state.pin) return;
    try {
      const resp = await fetch(`/api/authority-nearest?lat=${state.pin[0]}&lng=${state.pin[1]}`);
      if (!resp.ok) return;
      const data = await resp.json();
      if (data.authority) {
        renderAuthorityUI(data.authority);
        $("authority-email-input").value = data.authority.email;
        state.lastDetectedPin = [...state.pin];
      }
    } catch (_) {
      // Ignore error
    }
  });

  // ---------- Duplicate Check ----------
  async function checkDuplicate() {
    const wrap = $("dup-warning");
    $("dup-upvote-success").classList.add("hidden");
    if (!state.pin) {
      wrap.classList.add("hidden");
      state.activeDuplicateRef = null;
      return;
    }

    const cat = $("category-select").value;
    try {
      const resp = await fetch(
        `/api/duplicate?lat=${state.pin[0]}&lng=${state.pin[1]}&category=${encodeURIComponent(cat)}`
      );
      if (!resp.ok) return;
      const data = await resp.json();
      if (data.duplicate) {
        const dup = data.duplicate;
        state.activeDuplicateRef = dup.ref;
        $("dup-warning-text").innerHTML =
          `A similar report <strong>${escapeHtml(dup.ref)}</strong> (${escapeHtml(dup.category)}) ` +
          `already exists within ${CFG.dupRadiusM} m (${dup.votes} upvotes).`;
        wrap.classList.remove("hidden");
      } else {
        state.activeDuplicateRef = null;
        wrap.classList.add("hidden");
      }
    } catch (_) {
      wrap.classList.add("hidden");
    }
  }

  $("btn-upvote-dup").addEventListener("click", async () => {
    if (!state.activeDuplicateRef) return;
    const resp = await fetch(`/api/reports/${encodeURIComponent(state.activeDuplicateRef)}/upvote`, {
      method: "POST",
    });
    if (resp.ok) {
      const data = await resp.json();
      const dup = data.report;
      $("dup-warning-text").innerHTML =
        `A similar report <strong>${escapeHtml(dup.ref)}</strong> (${escapeHtml(dup.category)}) ` +
        `already exists within ${CFG.dupRadiusM} m (${dup.votes} upvotes).`;
      $("dup-upvote-success").classList.remove("hidden");
      refreshPickerReports();
    }
  });

  // ---------- Unified Pin Update ----------
  async function applyPinLocation(lat, lng, options = {}) {
    const { updateAddress = true, accuracy = null, fromGps = false, preloadedAuthority = null } = options;
    state.pin = [lat, lng];
    syncCoordInputs();
    renderPinOnMap();
    checkDuplicate();

    if (preloadedAuthority) {
      renderAuthorityUI(preloadedAuthority);
      $("authority-email-input").value = preloadedAuthority.email;
      state.lastDetectedPin = [lat, lng];
      return;
    }

    try {
      const resp = await fetch(`/api/reverse-geocode?lat=${lat}&lng=${lng}`);
      if (!resp.ok) return;
      const data = await resp.json();
      if (data.address && updateAddress) {
        $("address-input").value = data.address;
      }
      if (fromGps) {
        if (data.address) {
          const accText = accuracy ? `  (accuracy about ${Math.round(accuracy)} m)` : "";
          setAddrMessage("ok", data.address + accText);
        } else {
          setAddrMessage(
            "warn",
            `Location found (${lat.toFixed(5)}, ${lng.toFixed(5)}) but no street address could be looked up. Please type it in.`
          );
        }
      }
      if (data.authority) {
        renderAuthorityUI(data.authority);
        $("authority-email-input").value = data.authority.email;
        state.lastDetectedPin = [lat, lng];
      }
    } catch (_) {
      if (fromGps) {
        setAddrMessage(
          "warn",
          `Location found (${lat.toFixed(5)}, ${lng.toFixed(5)}) but no street address could be looked up. Please type it in.`
        );
      }
    }
  }

  // GPS button
  $("btn-gps").addEventListener("click", () => {
    const status = $("gps-status");
    if (!navigator.geolocation) {
      status.textContent = "Geolocation is not supported by your browser.";
      return;
    }
    status.textContent = "Locating...";
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        status.textContent = "";
        await applyPinLocation(pos.coords.latitude, pos.coords.longitude, {
          updateAddress: true,
          accuracy: pos.coords.accuracy,
          fromGps: true,
        });
      },
      () => {
        status.textContent = "Could not get your location. Check browser permission.";
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  });

  // Fill address from pin button
  $("btn-fill-addr").addEventListener("click", async () => {
    if (!state.pin) return;
    try {
      const resp = await fetch(`/api/reverse-geocode?lat=${state.pin[0]}&lng=${state.pin[1]}`);
      if (!resp.ok) return;
      const data = await resp.json();
      if (data.address) {
        $("address-input").value = data.address;
        setAddrMessage("ok", data.address);
      } else {
        setAddrMessage("warn", "Could not look up an address for this pin. Please type it in.");
      }
      if (data.authority) {
        renderAuthorityUI(data.authority);
        $("authority-email-input").value = data.authority.email;
        state.lastDetectedPin = [...state.pin];
      }
    } catch (_) {
      setAddrMessage("warn", "Could not look up an address for this pin. Please type it in.");
    }
  });

  // Forward geocode typed address when no pin is set
  async function tryGeocodeTypedAddress() {
    const q = $("address-input").value.trim();
    if (!q || state.pin !== null || state.lastTypedAddr === q) return;
    state.lastTypedAddr = q;
    try {
      const resp = await fetch(`/api/geocode?q=${encodeURIComponent(q)}`);
      if (!resp.ok) return;
      const data = await resp.json();
      if (data.found) {
        await applyPinLocation(data.lat, data.lng, {
          updateAddress: false,
          preloadedAuthority: data.authority,
        });
      }
    } catch (_) {
      // Ignore geocode error
    }
  }
  $("address-input").addEventListener("change", tryGeocodeTypedAddress);
  $("address-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      tryGeocodeTypedAddress();
    }
  });

  // Manual coordinate inputs
  function handleCoordInput() {
    const lat = parseFloat($("lat-input").value);
    const lng = parseFloat($("lng-input").value);
    if (Number.isNaN(lat) || Number.isNaN(lng)) return;
    if (lat === 0 && lng === 0) return;
    if (lat < -90 || lat > 90 || lng < -180 || lng > 180) return;
    if (pinMatches(state.pin, [lat, lng])) return;
    applyPinLocation(lat, lng, { updateAddress: true });
  }
  $("lat-input").addEventListener("change", handleCoordInput);
  $("lng-input").addEventListener("change", handleCoordInput);

  // ---------- Form Submission ----------
  $("report-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errBox = $("form-errors");
    errBox.innerHTML = "";

    const submitBtn = $("btn-submit-report");
    submitBtn.disabled = true;
    submitBtn.textContent = "Submitting...";

    const fd = new FormData();
    fd.append("category", $("category-select").value);
    fd.append("address", $("address-input").value.trim());
    fd.append("date", $("date-input").value);
    fd.append("time", $("time-input").value);
    fd.append("severity", $("severity-select").value);
    fd.append("notes", $("notes-input").value.trim());
    fd.append("authority_email", $("authority-email-input").value.trim());
    fd.append("authority_name", state.nearestAuth?.name || "Municipal Authority");
    fd.append("contact", $("contact-input").value.trim());
    fd.append("pinned", state.pin ? "true" : "false");
    if (state.pin) {
      fd.append("lat", String(state.pin[0]));
      fd.append("lng", String(state.pin[1]));
    }
    if (state.selectedPhoto) {
      fd.append("photo", state.selectedPhoto);
    }

    try {
      const resp = await fetch("/api/reports", { method: "POST", body: fd });
      const data = await resp.json();
      if (!resp.ok) {
        const errs = data.errors || [data.error || "Could not submit report."];
        errBox.innerHTML = errs.map((msg) => `<div class="alert alert-error">${escapeHtml(msg)}</div>`).join("");
        return;
      }

      showConfirmation(data.report, data.mailto_link);
      refreshPickerReports();
    } catch (_) {
      errBox.innerHTML = `<div class="alert alert-error">Network error while submitting the report.</div>`;
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Submit report";
    }
  });

  function showConfirmation(report, mailto) {
    $("report-form").classList.add("hidden");
    $("report-confirmation").classList.remove("hidden");
    $("confirm-success").innerHTML =
      `Report submitted. Your reference number is <strong>${escapeHtml(report.ref)}</strong>. Save it to track progress.`;
    $("confirm-sla").innerHTML =
      `Expected resolution: within <strong>${escapeHtml(report.target_human)}</strong> ` +
      `(target date ${escapeHtml(report.due_fmt)}). This is a target for this type of problem, not a guarantee.`;

    if (report.authority_email && mailto) {
      const authName = report.authority_name || "Municipal Authority";
      $("confirm-auth-card").innerHTML = `
        <div class="auth-card-submitted">
          <div class="auth-submitted-title">🏛️ Targeted Authority: ${escapeHtml(authName)}</div>
          <div class="auth-submitted-sub">Destination email: <code>${escapeHtml(report.authority_email)}</code></div>
        </div>
      `;
      $("confirm-auth-card").classList.remove("hidden");
      const link = $("confirm-mailto-link");
      link.href = mailto;
      link.textContent = `✉️ Email complaint to ${authName}`;
      $("confirm-mailto-wrap").classList.remove("hidden");
      $("confirm-no-auth").classList.add("hidden");
    } else {
      $("confirm-auth-card").classList.add("hidden");
      $("confirm-mailto-wrap").classList.add("hidden");
      $("confirm-no-auth").classList.remove("hidden");
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  $("btn-report-another").addEventListener("click", () => {
    state.pin = null;
    state.nearestAuth = null;
    state.lastDetectedPin = null;
    state.lastTypedAddr = null;
    state.activeDuplicateRef = null;

    $("report-form").reset();
    $("date-input").value = CFG.todayIso;
    $("time-input").value = CFG.currentTime;
    $("severity-select").value = "Medium";
    setPhotoFile(null);
    setAddrMessage(null, "");
    $("dup-warning").classList.add("hidden");
    $("form-errors").innerHTML = "";
    $("gps-status").textContent = "";
    $("authority-email-input").value = "";
    renderAuthorityUI(null);
    syncCoordInputs();
    renderPinOnMap();
    updateSlaBanner();

    $("report-confirmation").classList.add("hidden");
    $("report-form").classList.remove("hidden");
    setTimeout(() => state.pickerMap && state.pickerMap.invalidateSize(), 50);
  });

  // ---------- Map Tab ----------
  function ensureOverviewMap() {
    if (state.overviewMap) return;
    state.overviewMap = L.map("overview-map").setView(CFG.center, 12);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(state.overviewMap);
    state.overviewLayer = L.layerGroup().addTo(state.overviewMap);
  }

  async function loadMapTab() {
    const filter = $("map-filter-select").value;
    try {
      const resp = await fetch(`/api/reports?category=${encodeURIComponent(filter)}`);
      if (!resp.ok) return;
      const data = await resp.json();
      const reports = data.reports || [];
      const stats = data.stats || { total: 0, open: 0, overdue: 0, resolved: 0 };

      $("metric-total").textContent = stats.total;
      $("metric-open").textContent = stats.open;
      $("metric-overdue").textContent = stats.overdue;
      $("metric-resolved").textContent = stats.resolved;

      if (state.overviewLayer) {
        state.overviewLayer.clearLayers();
        reports.forEach((r) => {
          L.marker([r.lat, r.lng], { icon: coloredIcon(r.status_color) })
            .bindPopup(
              `${escapeHtml(r.ref)} · ${escapeHtml(r.category)} · ${escapeHtml(r.status_label)} · ${escapeHtml(r.deadline_text)}`
            )
            .addTo(state.overviewLayer);
        });
      }

      const listEl = $("recent-reports-list");
      if (!reports.length) {
        listEl.innerHTML = `<p>No reports yet.</p>`;
        return;
      }

      const recent = reports.slice(-8).reverse();
      listEl.innerHTML = recent
        .map(
          (r) => `
          <div class="recent-item">
            <div>
              ${
                r.photo_url
                  ? `<img src="${escapeHtml(r.photo_url)}" alt="${escapeHtml(r.ref)}">`
                  : `<div class="recent-item-empty-img"></div>`
              }
            </div>
            <div class="recent-text">
              <strong>${escapeHtml(r.ref)}</strong> · ${escapeHtml(r.category)} · ${escapeHtml(r.status_label)}<br>
              ${escapeHtml(r.address || "Pinned location")} · ${escapeHtml(r.severity)} · ${r.votes} upvotes<br>
              Target: ${escapeHtml(r.due_fmt)} (${escapeHtml(r.deadline_text)})
            </div>
          </div>
        `
        )
        .join("");
    } catch (_) {
      // Ignore error
    }
  }

  $("map-filter-select").addEventListener("change", loadMapTab);

  // ---------- Track Tab ----------
  function renderTrackedReport(rep) {
    const container = $("track-result");
    const authPart = rep.authority_name
      ? ` · Authority: <strong>${escapeHtml(rep.authority_name)}</strong> (${escapeHtml(rep.authority_email || "")})`
      : "";

    let statusBanner = "";
    if (rep.status >= CFG.resolvedIndex) {
      if (rep.resolved_on_fmt) {
        const outcome =
          rep.days_after_due <= 0
            ? "(within the target time)."
            : `(${rep.days_after_due} day${rep.days_after_due !== 1 ? "s" : ""} after the target date).`;
        statusBanner = `<div class="alert alert-success">Resolved on ${escapeHtml(rep.resolved_on_fmt)} ${escapeHtml(outcome)}</div>`;
      } else {
        statusBanner = `<div class="alert alert-success">Resolved.</div>`;
      }
    } else if (rep.is_overdue) {
      statusBanner = `<div class="alert alert-error">Target date was ${escapeHtml(rep.due_fmt)}. This report is ${escapeHtml(rep.deadline_text)}.</div>`;
    } else {
      statusBanner = `<div class="alert alert-info">Target: within ${escapeHtml(rep.target_human)}, by ${escapeHtml(rep.due_fmt)} (${escapeHtml(rep.deadline_text)}). This is a target, not a guarantee.</div>`;
    }

    const pct = Math.round(((rep.status + 1) / CFG.statuses.length) * 100);
    const stepsHtml = CFG.statuses
      .map((label, idx) => `<div class="status-step">${idx <= rep.status ? "✅" : "⬜"} ${escapeHtml(label)}</div>`)
      .join("");

    const advanceHtml =
      rep.status < CFG.resolvedIndex
        ? `
        <div class="track-advance-wrap">
          <button type="button" id="btn-advance-status" class="btn btn-secondary">Demo: advance status</button>
          <p class="caption">In a live system the municipality updates this. The button only simulates it.</p>
        </div>
      `
        : "";

    container.innerHTML = `
      <h3 class="track-heading">${escapeHtml(rep.ref)} · ${escapeHtml(rep.status_label)}</h3>
      <p class="caption">
        ${escapeHtml(rep.category)} · ${escapeHtml(rep.address || "Pinned location")} · ${escapeHtml(rep.severity)} ·
        ${rep.votes} upvotes${authPart} · observed ${escapeHtml(rep.when_formatted)}
      </p>
      ${statusBanner}
      ${rep.photo_url ? `<img src="${escapeHtml(rep.photo_url)}" alt="${escapeHtml(rep.ref)}" class="track-photo">` : ""}
      <div class="progress-track"><div class="progress-fill" style="width:${pct}%"></div></div>
      ${stepsHtml}
      ${advanceHtml}
    `;

    const advBtn = $("btn-advance-status");
    if (advBtn) {
      advBtn.addEventListener("click", async () => {
        advBtn.disabled = true;
        const resp = await fetch(`/api/reports/${encodeURIComponent(rep.ref)}/advance`, {
          method: "POST",
        });
        if (resp.ok) {
          const data = await resp.json();
          renderTrackedReport(data.report);
          refreshPickerReports();
        }
      });
    }
  }

  let trackTimer = null;
  async function lookupTrackedReport() {
    const ref = $("track-ref-input").value.trim().toUpperCase();
    const container = $("track-result");
    if (!ref) {
      container.innerHTML = "";
      return;
    }

    try {
      const resp = await fetch(`/api/reports/${encodeURIComponent(ref)}`);
      if (resp.status === 404) {
        container.innerHTML = `<div class="alert alert-error">No report found with that reference on this machine.</div>`;
        return;
      }
      if (!resp.ok) return;
      const data = await resp.json();
      renderTrackedReport(data.report);
    } catch (_) {
      // Ignore transient error
    }
  }

  $("track-ref-input").addEventListener("input", () => {
    clearTimeout(trackTimer);
    trackTimer = setTimeout(lookupTrackedReport, 220);
  });
  $("track-ref-input").addEventListener("change", lookupTrackedReport);

  // ---------- Init ----------
  updateSlaBanner();
  ensurePickerMap();
})();
