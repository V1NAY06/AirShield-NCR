const API_BASE_URL =
    window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost"
        ? "http://127.0.0.1:8000"
        : "/api";
const REFRESH_INTERVAL_MS = 5 * 60 * 1000;
const NCR_CITIES = [
    { slug: "delhi", label: "Delhi" },
    { slug: "noida", label: "Noida" },
    { slug: "gurugram", label: "Gurugram" },
    { slug: "ghaziabad", label: "Ghaziabad" },
    { slug: "faridabad", label: "Faridabad" },
];

let isRefreshing = false;

function getSelectedCity() {
    const saved = window.localStorage.getItem("airshield_city");
    if (saved && NCR_CITIES.some((c) => c.slug === saved)) {
        return saved;
    }
    return "delhi";
}

function setSelectedCity(slug) {
    if (NCR_CITIES.some((c) => c.slug === slug)) {
        window.localStorage.setItem("airshield_city", slug);
    }
}

function getCurrentPageName() {
    const bodyPage = document.body?.dataset?.page;
    if (bodyPage) return bodyPage;
    const file = window.location.pathname.split("/").pop() || "index.html";
    return file.toLowerCase();
}

async function fetchApi(path, { forceRefresh = false, method = "GET" } = {}) {
    let url = `${API_BASE_URL}${path}`;
    if (forceRefresh && method === "GET") {
        const sep = url.includes("?") ? "&" : "?";
        url += `${sep}refresh=true`;
    }
    const response = await fetch(url, {
        method,
        cache: "no-store",
    });
    if (!response.ok) {
        const body = await response.json().catch(() => null);
        const detail = body?.detail;
        throw new Error(typeof detail === "string" ? detail : `HTTP ${response.status}`);
    }
    return response.json();
}

function formatNum(value, unit = "", digits = null) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) {
        return "Data unavailable";
    }
    const num = Number(value);
    const formatted = digits !== null ? num.toFixed(digits) : String(num);
    return unit ? `${formatted} ${unit}` : formatted;
}

function formatTimestamp(ts) {
    if (!ts) return "Data unavailable";
    return String(ts).replace("T", " ").replace("+00:00", " UTC");
}

function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
}

function createFreshnessBadge(freshness) {
    const map = {
        "real-time": { cls: "freshness-pill freshness-realtime", label: "Real-time" },
        latest_available: { cls: "freshness-pill freshness-latest", label: "Latest Available" },
        historical_recent: { cls: "freshness-pill freshness-historical", label: "Recent History" },
        historical: { cls: "freshness-pill freshness-historical", label: "Historical" },
        forecast: { cls: "freshness-pill freshness-forecast", label: "Forecast" },
        unavailable: { cls: "freshness-pill freshness-unavailable", label: "Data unavailable" },
    };
    const cfg = map[freshness] || map.unavailable;
    return el("span", cfg.cls, cfg.label);
}

function categoryStatusClass(category) {
    if (!category) return "status-warning";
    const c = String(category).toLowerCase();
    if (c === "good" || c === "satisfactory" || c === "online" || c === "available") return "status-online";
    if (c === "moderate") return "status-info";
    if (c === "poor" || c === "very poor" || c === "warning") return "status-warning";
    if (c === "severe" || c === "severe+" || c === "critical") return "status-critical";
    return "status-warning";
}

function renderMetaBar(container, data) {
    if (!container) return;
    container.replaceChildren();
    if (!data || data.status === "unavailable") {
        container.appendChild(createFreshnessBadge("unavailable"));
        container.appendChild(el("span", "unavailable-text", "Source & measurement timestamp unavailable"));
        return;
    }
    container.appendChild(createFreshnessBadge(data.freshness));
    const srcSpan = el("span");
    srcSpan.append("Source: ", el("strong", "", data.source || "Data unavailable"));
    container.appendChild(srcSpan);

    const stSpan = el("span");
    stSpan.append("Station / Grid: ", el("strong", "", data.station_display || data.station_name || "Data unavailable"));
    container.appendChild(stSpan);

    const tsSpan = el("span");
    tsSpan.append("Observed: ", el("strong", "", `${formatTimestamp(data.observed_at)} (${data.timezone || "IST"})`));
    container.appendChild(tsSpan);
}

function renderLineChart(container, points, valueKey, title, unit, strokeColor = "#2563eb") {
    if (!container) return;
    container.replaceChildren();
    const valid = (points || []).filter((p) => p && p[valueKey] !== null && p[valueKey] !== undefined);
    if (valid.length < 2) {
        const box = el("div", "chart-placeholder");
        box.appendChild(el("strong", "", title));
        box.appendChild(el("span", "unavailable-text", "Data unavailable — insufficient verified points to plot."));
        container.appendChild(box);
        return;
    }

    const values = valid.map((p) => Number(p[valueKey]));
    const minVal = Math.min(...values);
    const maxVal = Math.max(...values);
    const span = maxVal - minVal || 1;

    const width = 760;
    const height = 200;
    const padX = 28;
    const padY = 20;
    const innerW = width - padX * 2;
    const innerH = height - padY * 2;

    const coords = valid.map((p, idx) => {
        const x = padX + (idx / (valid.length - 1)) * innerW;
        const y = padY + innerH - ((Number(p[valueKey]) - minVal) / span) * innerH;
        return { x, y, time: p.time, val: Number(p[valueKey]) };
    });

    const svgNS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(svgNS, "svg");
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", title);

    // Subtle horizontal grid lines
    for (let i = 0; i <= 3; i += 1) {
        const gy = padY + (i / 3) * innerH;
        const line = document.createElementNS(svgNS, "line");
        line.setAttribute("x1", String(padX));
        line.setAttribute("x2", String(width - padX));
        line.setAttribute("y1", String(gy));
        line.setAttribute("y2", String(gy));
        line.setAttribute("stroke", "#e2e8f0");
        line.setAttribute("stroke-width", "1");
        svg.appendChild(line);
    }

    const polyPoints = coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
    const areaPoints = `${coords[0].x.toFixed(1)},${height - padY} ${polyPoints} ${coords[coords.length - 1].x.toFixed(1)},${height - padY}`;

    const area = document.createElementNS(svgNS, "polygon");
    area.setAttribute("points", areaPoints);
    area.setAttribute("fill", strokeColor);
    area.setAttribute("fill-opacity", "0.10");
    svg.appendChild(area);

    const polyline = document.createElementNS(svgNS, "polyline");
    polyline.setAttribute("fill", "none");
    polyline.setAttribute("stroke", strokeColor);
    polyline.setAttribute("stroke-width", "2.5");
    polyline.setAttribute("stroke-linejoin", "round");
    polyline.setAttribute("points", polyPoints);
    svg.appendChild(polyline);

    // First & last point dots
    [coords[0], coords[coords.length - 1]].forEach((pt) => {
        const circle = document.createElementNS(svgNS, "circle");
        circle.setAttribute("cx", pt.x.toFixed(1));
        circle.setAttribute("cy", pt.y.toFixed(1));
        circle.setAttribute("r", "4");
        circle.setAttribute("fill", strokeColor);
        svg.appendChild(circle);
    });

    const wrap = el("div", "svg-chart-wrap");
    wrap.appendChild(svg);

    const caption = el("div", "svg-chart-caption");
    caption.appendChild(el("span", "", `${title} (${valid.length} hourly points)`));
    caption.appendChild(
        el("span", "", `Min: ${minVal.toFixed(1)} ${unit} • Max: ${maxVal.toFixed(1)} ${unit} • Latest: ${values[values.length - 1].toFixed(1)} ${unit}`),
    );
    caption.appendChild(
        el("span", "", `${formatTimestamp(valid[0].time)} → ${formatTimestamp(valid[valid.length - 1].time)}`),
    );
    wrap.appendChild(caption);
    container.appendChild(wrap);
}

function setupSidebar() {
    const sidebar = document.getElementById("sidebar");
    const toggle = document.getElementById("sidebarToggle");
    const mobile = document.getElementById("mobileMenu");
    if (toggle && sidebar) {
        toggle.addEventListener("click", () => sidebar.classList.toggle("collapsed"));
    }
    if (mobile && sidebar) {
        mobile.addEventListener("click", () => sidebar.classList.toggle("open"));
    }
}

function setupTopbarControls(onCityOrRefresh) {
    const topbarRight = document.querySelector(".topbar-right");
    if (!topbarRight) return;

    // Remove static placeholder "Updated" / "LIVE MONITORING" confusion cleanly by adding live controls
    let controls = document.getElementById("airshieldTopbarControls");
    if (!controls) {
        controls = el("div", "topbar-controls");
        controls.id = "airshieldTopbarControls";

        const select = el("select", "city-select-control");
        select.id = "globalCitySelect";
        select.setAttribute("aria-label", "Select NCR City");
        NCR_CITIES.forEach((c) => {
            const opt = el("option", "", c.label);
            opt.value = c.slug;
            if (c.slug === getSelectedCity()) opt.selected = true;
            select.appendChild(opt);
        });
        select.addEventListener("change", () => {
            setSelectedCity(select.value);
            onCityOrRefresh(false);
        });

        const refreshBtn = el("button", "refresh-button");
        refreshBtn.id = "globalRefreshBtn";
        refreshBtn.type = "button";
        const icon = el("i", "fa-solid fa-arrows-rotate");
        refreshBtn.appendChild(icon);
        refreshBtn.appendChild(el("span", "", "Refresh"));
        refreshBtn.addEventListener("click", () => onCityOrRefresh(true));

        controls.appendChild(select);
        controls.appendChild(refreshBtn);
        topbarRight.prepend(controls);
    }
}

function setLoadingState(loading) {
    isRefreshing = loading;
    const btn = document.getElementById("globalRefreshBtn");
    if (btn) {
        btn.disabled = loading;
        btn.classList.toggle("is-loading", loading);
        const label = btn.querySelector("span");
        if (label) label.textContent = loading ? "Loading..." : "Refresh";
    }
}

function updateTopbarApiStatus(online, timestampText) {
    const liveStatus = document.querySelector(".topbar-right .live-status span:last-child");
    const liveDot = document.querySelector(".topbar-right .live-status .live-dot");
    if (liveStatus) {
        liveStatus.textContent = online ? "API Online" : "API Offline";
    }
    if (liveDot) {
        liveDot.style.background = online ? "#16a34a" : "#dc2626";
    }
    const metricSpan = document.querySelector(".topbar-right .topbar-metric span");
    if (metricSpan) {
        metricSpan.textContent = timestampText || "Unavailable";
    }
}

function renderNcrTable(tbody, cities) {
    if (!tbody) return;
    tbody.replaceChildren();
    if (!cities || !cities.length) {
        const tr = el("tr");
        const td = el("td", "unavailable-text", "Data unavailable");
        td.colSpan = 11;
        tr.appendChild(td);
        tbody.appendChild(tr);
        return;
    }

    cities.forEach((c) => {
        const tr = el("tr");
        const p = c.pollutants || {};
        tr.appendChild(el("td", "", "")).appendChild(el("strong", "", c.city));
        tr.appendChild(el("td", "", c.aqi !== null && c.aqi !== undefined ? String(c.aqi) : "Data unavailable"));

        const catTd = el("td");
        catTd.appendChild(el("span", categoryStatusClass(c.category), c.category || "Data unavailable"));
        tr.appendChild(catTd);

        tr.appendChild(el("td", "", formatNum(p.pm25, "µg/m³")));
        tr.appendChild(el("td", "", formatNum(p.pm10, "µg/m³")));
        tr.appendChild(el("td", "", formatNum(p.no2, "µg/m³")));
        tr.appendChild(el("td", "", formatNum(p.so2, "µg/m³")));
        tr.appendChild(el("td", "", formatNum(p.co_mgm3, "mg/m³")));
        tr.appendChild(el("td", "", formatNum(p.o3, "µg/m³")));
        tr.appendChild(el("td", "", c.station_display || c.source || "Data unavailable"));

        const tsTd = el("td");
        tsTd.appendChild(createFreshnessBadge(c.freshness));
        tsTd.appendChild(el("div", "table-subtext", formatTimestamp(c.observed_at)));
        tr.appendChild(tsTd);

        tbody.appendChild(tr);
    });
}

/* =========================================================
   PAGE: OVERVIEW (index.html)
========================================================= */
async function loadIndexPage(forceRefresh) {
    const city = getSelectedCity();
    const [wxRes, aqiRes, ncrRes, fcRes, fireRes, healthRes] = await Promise.allSettled([
        fetchApi(`/weather/?city=${city}`, { forceRefresh }),
        fetchApi(`/aqi/?city=${city}`, { forceRefresh }),
        fetchApi("/aqi/ncr", { forceRefresh }),
        fetchApi(`/forecast/?city=${city}`, { forceRefresh }),
        fetchApi("/fire/", { forceRefresh }),
        fetchApi("/system/health", { forceRefresh }),
    ]);

    const apiOnline = wxRes.status === "fulfilled" || aqiRes.status === "fulfilled";
    if (wxRes.status === "fulfilled") {
        const w = wxRes.value;
        document.querySelectorAll('[data-weather="temperature"]').forEach((n) => (n.textContent = formatNum(w.temperature, "°C")));
        document.querySelectorAll('[data-weather="humidity"]').forEach((n) => (n.textContent = formatNum(w.humidity, "%")));
        document.querySelectorAll('[data-weather="wind"]').forEach((n) => (n.textContent = formatNum(w.wind_speed, "km/h")));
        document.querySelectorAll('[data-weather="pressure"]').forEach((n) => (n.textContent = formatNum(w.pressure, "hPa")));
        document.querySelectorAll("[data-weather-status]").forEach((n) => {
            n.className = "status-online";
            n.textContent = "Live";
        });
        const wxUpd = document.getElementById("weatherUpdated");
        if (wxUpd) {
            wxUpd.textContent = `${w.city} • Condition: ${w.condition} • Observed: ${formatTimestamp(w.observed_at)} IST • Source: ${w.source}`;
        }
    } else {
        document.querySelectorAll("[data-weather]").forEach((n) => (n.textContent = "Data unavailable"));
        document.querySelectorAll("[data-weather-status]").forEach((n) => {
            n.className = "status-critical";
            n.textContent = "Unavailable";
        });
        const wxUpd = document.getElementById("weatherUpdated");
        if (wxUpd) wxUpd.textContent = "Data unavailable — weather service unreachable.";
    }

    if (aqiRes.status === "fulfilled") {
        const aq = aqiRes.value;
        const aqiEl = document.getElementById("currentAQI");
        const statusEl = document.getElementById("aqiStatus");
        const pmMetaEl = document.getElementById("pm25Meta");
        if (aqiEl) aqiEl.textContent = aq.aqi !== null && aq.aqi !== undefined ? String(aq.aqi) : "Data unavailable";
        if (statusEl) {
            statusEl.textContent = aq.category
                ? `${aq.category} • ${aq.aqi_scale || "AQI"} (${aq.city})`
                : "Data unavailable";
        }
        document.querySelectorAll('[data-air-quality="pm25"]').forEach((n) => {
            n.textContent = formatNum(aq.pollutants?.pm25, "µg/m³");
        });
        if (pmMetaEl) {
            pmMetaEl.textContent = `${aq.station_display || aq.source || "Data unavailable"} • ${formatTimestamp(aq.observed_at)}`;
        }
        renderMetaBar(document.getElementById("overviewAqMeta"), aq);
        renderLineChart(
            document.getElementById("overviewPm25Chart"),
            aq.hourly_recent || [],
            "pm25",
            `${aq.city} Recent 24H PM2.5`,
            "µg/m³",
            "#2563eb",
        );
        updateTopbarApiStatus(true, `${aq.city}: ${formatTimestamp(aq.observed_at)}`);
    } else {
        const aqiEl = document.getElementById("currentAQI");
        if (aqiEl) aqiEl.textContent = "Data unavailable";
        const statusEl = document.getElementById("aqiStatus");
        if (statusEl) statusEl.textContent = "Air quality service unavailable";
        document.querySelectorAll('[data-air-quality="pm25"]').forEach((n) => (n.textContent = "Data unavailable"));
        renderMetaBar(document.getElementById("overviewAqMeta"), null);
        updateTopbarApiStatus(apiOnline, "AQ unavailable");
    }

    if (ncrRes.status === "fulfilled") {
        renderNcrTable(document.getElementById("overviewNcrTableBody"), ncrRes.value.cities);
    } else {
        renderNcrTable(document.getElementById("overviewNcrTableBody"), []);
    }

    if (fcRes.status === "fulfilled") {
        const fc = fcRes.value;
        renderLineChart(
            document.getElementById("overviewForecastChart"),
            fc.hourly || [],
            "cpcb_naqi",
            `${fc.city} 72-Hour CPCB NAQI Forecast`,
            "AQI",
            "#7c3aed",
        );
    } else {
        renderLineChart(document.getElementById("overviewForecastChart"), [], "cpcb_naqi", "72-Hour Forecast", "AQI");
    }

    // Risk Drivers computed strictly from live APIs
    const riskList = document.getElementById("overviewRiskDrivers");
    if (riskList) {
        riskList.replaceChildren();
        const aq = aqiRes.status === "fulfilled" ? aqiRes.value : null;
        const wx = wxRes.status === "fulfilled" ? wxRes.value : null;
        const fire = fireRes.status === "fulfilled" ? fireRes.value : null;

        const items = [
            {
                num: "01",
                title: "PM2.5 Concentration",
                sub: aq?.pollutants?.pm25 !== null && aq?.pollutants?.pm25 !== undefined
                    ? `${aq.city}: ${aq.pollutants.pm25} µg/m³ (${aq.category || "Measured"})`
                    : "Data unavailable",
                badgeCls: categoryStatusClass(aq?.category),
                badgeTxt: aq?.category || "Unavailable",
            },
            {
                num: "02",
                title: "Boundary Layer & Dispersion",
                sub: wx?.boundary_layer_height_m !== null && wx?.boundary_layer_height_m !== undefined
                    ? `PBL: ${wx.boundary_layer_height_m} m • Wind: ${wx.wind_speed} km/h`
                    : "Data unavailable",
                badgeCls: categoryStatusClass(wx?.ventilation_status === "Very Poor" ? "Severe" : wx?.ventilation_status),
                badgeTxt: wx?.ventilation_status || "Unavailable",
            },
            {
                num: "03",
                title: "Ground Monitoring Network",
                sub: aq?.ground_station?.available
                    ? `${aq.ground_station.provider}: ${aq.ground_station.station_name}`
                    : "Station API key not configured (using CAMS grid)",
                badgeCls: aq?.ground_station?.available ? "status-online" : "status-warning",
                badgeTxt: aq?.ground_station?.available ? "Active" : "Unconfigured",
            },
            {
                num: "04",
                title: "Regional Fire Activity",
                sub: fire
                    ? `NASA EONET open wildfires: ${fire.summary?.eonet_open_wildfires ?? "Unavailable"} • FIRMS: ${fire.firms?.available ? `${fire.firms.hotspot_count} hotspots` : "Key not configured"}`
                    : "Data unavailable",
                badgeCls: fire?.eonet?.available ? "status-info" : "status-warning",
                badgeTxt: fire?.firms?.available ? "FIRMS Live" : (fire?.eonet?.available ? "EONET Live" : "Unavailable"),
            },
        ];

        items.forEach((it) => {
            const row = el("div", "ranked-item");
            row.appendChild(el("div", "ranked-number", it.num));
            const content = el("div", "ranked-content");
            content.appendChild(el("strong", "", it.title));
            content.appendChild(el("span", "", it.sub));
            row.appendChild(content);
            row.appendChild(el("span", it.badgeCls, it.badgeTxt));
            riskList.appendChild(row);
        });
    }

    // Platform Services live from /system/health
    const svcGrid = document.getElementById("overviewServicesGrid");
    const svcSummary = document.getElementById("overviewServicesSummary");
    if (svcGrid && healthRes.status === "fulfilled") {
        const h = healthRes.value;
        const svcs = h.services || {};
        const entries = [
            { title: "FastAPI Backend", desc: "Core API service", status: h.api === "online" ? "Online" : "Offline", ok: h.api === "online" },
            { title: "Weather & PBL", desc: "Open-Meteo", status: svcs.weather?.status === "online" ? "Connected" : "Unavailable", ok: svcs.weather?.status === "online" },
            { title: "Air Quality Grid", desc: "Open-Meteo (CAMS)", status: svcs.open_meteo_air_quality?.status === "online" ? "Connected" : "Unavailable", ok: svcs.open_meteo_air_quality?.status === "online" },
            { title: "Ground Stations", desc: "CPCB / OpenAQ / WAQI", status: svcs.ground_stations?.status === "online" ? "Connected" : "Key Required", ok: svcs.ground_stations?.status === "online" },
            { title: "NASA EONET / FIRMS", desc: "Satellite fire feeds", status: svcs.nasa_firms?.status === "online" ? "FIRMS Live" : (svcs.nasa_eonet?.status === "online" ? "EONET Only" : "Unavailable"), ok: svcs.nasa_eonet?.status === "online" },
            { title: "Archived CPCB CSV", desc: svcs.historical_cpcb_csv?.record_count ? `${svcs.historical_cpcb_csv.record_count} historical rows` : "Dataset", status: svcs.historical_cpcb_csv?.status === "available" ? "Historical Ready" : "Unavailable", ok: svcs.historical_cpcb_csv?.status === "available" },
        ];
        svcGrid.replaceChildren();
        entries.forEach((s) => {
            const card = el("div", "service-card");
            const head = el("div", "service-card-header");
            const iconBox = el("div", "service-icon");
            iconBox.appendChild(el("i", "fa-solid fa-server"));
            head.appendChild(iconBox);
            head.appendChild(el("span", s.ok ? "status-online" : "status-warning", s.status));
            card.appendChild(head);
            card.appendChild(el("strong", "", s.title));
            card.appendChild(el("span", "", s.desc));
            svcGrid.appendChild(card);
        });
        if (svcSummary) {
            svcSummary.className = "status-online";
            svcSummary.textContent = "Live Health Checked";
        }
    }
}

/* =========================================================
   PAGE: POLLUTANTS (pollutants.html)
========================================================= */
async function loadPollutantsPage(forceRefresh) {
    const city = getSelectedCity();
    const [aqRes, ncrRes] = await Promise.allSettled([
        fetchApi(`/aqi/?city=${city}`, { forceRefresh }),
        fetchApi("/aqi/ncr", { forceRefresh }),
    ]);

    const cardsRoot = document.getElementById("pollutantCardsGrid");
    const metaRoot = document.getElementById("pollutantsMetaBar");
    const chartRoot = document.getElementById("pollutantsTrendChart");
    const ncrBody = document.getElementById("pollutantsNcrTableBody");

    if (aqRes.status === "fulfilled") {
        const aq = aqRes.value;
        updateTopbarApiStatus(true, `${aq.city}: ${formatTimestamp(aq.observed_at)}`);
        renderMetaBar(metaRoot, aq);

        const p = aq.pollutants || {};
        const defs = [
            { name: "PM2.5", sub: "Fine particulate matter", val: p.pm25, unit: "µg/m³", icon: "fa-smog" },
            { name: "PM10", sub: "Coarse particulate matter", val: p.pm10, unit: "µg/m³", icon: "fa-cloud" },
            { name: "NO2", sub: "Nitrogen dioxide", val: p.no2, unit: "µg/m³", icon: "fa-industry" },
            { name: "SO2", sub: "Sulphur dioxide", val: p.so2, unit: "µg/m³", icon: "fa-flask" },
            { name: "CO", sub: "Carbon monoxide", val: p.co_mgm3, unit: "mg/m³", icon: "fa-car" },
            { name: "O3", sub: "Ground-level ozone", val: p.o3, unit: "µg/m³", icon: "fa-sun" },
        ];

        if (cardsRoot) {
            cardsRoot.replaceChildren();
            defs.forEach((d) => {
                const card = el("article", "kpi-card");
                const hdr = el("div", "kpi-header");
                hdr.appendChild(el("span", "card-label", `${d.name} (${aq.city})`));
                const ic = el("div", "topbar-icon");
                ic.appendChild(el("i", `fa-solid ${d.icon}`));
                hdr.appendChild(ic);
                card.appendChild(hdr);
                card.appendChild(el("div", "kpi-value", formatNum(d.val, d.unit)));
                card.appendChild(el("div", "kpi-meta", `${d.sub} • ${aq.aqi !== null ? `City AQI: ${aq.aqi} (${aq.category})` : "AQI unavailable"}`));
                cardsRoot.appendChild(card);
            });
        }

        renderLineChart(chartRoot, aq.hourly_recent || [], "pm25", `${aq.city} Recent 24H PM2.5`, "µg/m³", "#0284c7");
    } else {
        updateTopbarApiStatus(false, "API unavailable");
        renderMetaBar(metaRoot, null);
        if (cardsRoot) {
            cardsRoot.replaceChildren(el("div", "card unavailable-text", "Data unavailable — unable to load pollutant measurements."));
        }
        renderLineChart(chartRoot, [], "pm25", "PM2.5 Trend", "µg/m³");
    }

    if (ncrRes.status === "fulfilled") {
        renderNcrTable(ncrBody, ncrRes.value.cities);
    } else {
        renderNcrTable(ncrBody, []);
    }
}

/* =========================================================
   PAGE: HOTSPOTS (hotspots.html)
========================================================= */
async function loadHotspotsPage(forceRefresh) {
    const [ncrRes, pblRes] = await Promise.allSettled([
        fetchApi("/aqi/ncr", { forceRefresh }),
        fetchApi(`/weather/inversion-pbl?city=${getSelectedCity()}`, { forceRefresh }),
    ]);

    const kpiRoot = document.getElementById("hotspotsKpiGrid");
    const tbody = document.getElementById("hotspotsTableBody");
    const detailRoot = document.getElementById("hotspotSelectedDetail");

    if (ncrRes.status === "fulfilled") {
        const ncr = ncrRes.value;
        const cities = [...(ncr.cities || [])].sort((a, b) => (b.aqi ?? -1) - (a.aqi ?? -1));
        updateTopbarApiStatus(true, `NCR Cities: ${ncr.available_count}/${ncr.city_count}`);

        if (kpiRoot) {
            kpiRoot.replaceChildren();
            const highest = ncr.highest_aqi_city;
            const kpis = [
                { label: "NCR CITIES MONITORED", val: String(ncr.available_count), meta: `Out of ${ncr.city_count} target cities` },
                { label: "HIGHEST AQI CITY", val: highest ? `${highest.city} (${highest.aqi})` : "Data unavailable", meta: highest ? `${highest.category} • ${formatTimestamp(highest.observed_at)}` : "No measurements" },
                { label: "SELECTED CITY", val: getSelectedCity().toUpperCase(), meta: "Click any city row below to inspect" },
                { label: "PBL HEIGHT", val: pblRes.status === "fulfilled" ? formatNum(pblRes.value.current?.boundary_layer_height_m, "m") : "Data unavailable", meta: "Open-Meteo Atmospheric Boundary Layer" },
            ];
            kpis.forEach((k) => {
                const c = el("div", "kpi-card");
                c.appendChild(el("div", "kpi-header")).appendChild(el("span", "card-label", k.label));
                c.appendChild(el("div", "kpi-value", k.val));
                c.appendChild(el("div", "kpi-meta", k.meta));
                kpiRoot.appendChild(c);
            });
        }

        renderNcrTable(tbody, cities);

        const activeCity = cities.find((c) => c.slug === getSelectedCity()) || cities[0];
        if (detailRoot && activeCity) {
            detailRoot.replaceChildren();
            detailRoot.appendChild(el("h3", "card-title", `${activeCity.city} — Live Measurements`));
            const meta = el("div", "data-meta-bar");
            renderMetaBar(meta, activeCity);
            detailRoot.appendChild(meta);

            const p = activeCity.pollutants || {};
            const rows = [
                ["AQI", activeCity.aqi !== null ? `${activeCity.aqi} (${activeCity.category})` : "Data unavailable"],
                ["PM2.5", formatNum(p.pm25, "µg/m³")],
                ["PM10", formatNum(p.pm10, "µg/m³")],
                ["NO2", formatNum(p.no2, "µg/m³")],
                ["SO2", formatNum(p.so2, "µg/m³")],
                ["CO", formatNum(p.co_mgm3, "mg/m³")],
                ["O3", formatNum(p.o3, "µg/m³")],
            ];
            rows.forEach(([label, val]) => {
                const r = el("div", "metric-row");
                r.appendChild(el("span", "", label));
                r.appendChild(el("strong", "", val));
                detailRoot.appendChild(r);
            });
        }
    } else {
        updateTopbarApiStatus(false, "API unavailable");
        renderNcrTable(tbody, []);
    }
}

/* =========================================================
   PAGE: FORECAST (aqi-forecast.html)
========================================================= */
let activeForecastMetric = "cpcb_naqi";
let latestForecastPayload = null;

function renderForecastMetricChart() {
    const chartEl = document.getElementById("aqiForecastChart");
    if (!latestForecastPayload) {
        renderLineChart(chartEl, [], activeForecastMetric, "72-Hour Forecast", "");
        return;
    }
    const labels = {
        cpcb_naqi: ["72-Hour CPCB NAQI Forecast", "AQI", "#2563eb"],
        pm25: ["72-Hour PM2.5 Forecast", "µg/m³", "#dc2626"],
        pm10: ["72-Hour PM10 Forecast", "µg/m³", "#d97706"],
        o3: ["72-Hour O3 Forecast", "µg/m³", "#059669"],
        no2: ["72-Hour NO2 Forecast", "µg/m³", "#7c3aed"],
        boundary_layer_height_m: ["72-Hour PBL Height Forecast", "m", "#0284c7"],
    };
    const [title, unit, color] = labels[activeForecastMetric] || labels.cpcb_naqi;
    renderLineChart(chartEl, latestForecastPayload.hourly || [], activeForecastMetric, `${latestForecastPayload.city}: ${title}`, unit, color);
}

async function loadForecastPage(forceRefresh) {
    const city = getSelectedCity();
    const kpiRoot = document.getElementById("forecastKpiGrid");
    const metaRoot = document.getElementById("forecastMetaBar");
    const tbody = document.getElementById("forecastHourlyTableBody");

    try {
        const fc = await fetchApi(`/forecast/?city=${city}`, { forceRefresh });
        latestForecastPayload = fc;
        updateTopbarApiStatus(true, `${fc.city} 72H Forecast`);

        if (metaRoot) {
            metaRoot.replaceChildren();
            metaRoot.appendChild(createFreshnessBadge("forecast"));
            metaRoot.appendChild(el("span", "", `Source: ${fc.source} • Horizon: ${fc.horizon_hours} hours • Timezone: ${fc.timezone}`));
        }

        const w = fc.windows || {};
        const peak = fc.peak_forecast;
        if (kpiRoot) {
            kpiRoot.replaceChildren();
            const cards = [
                { label: "PEAK 72H AQI", val: peak ? String(peak.aqi) : "Data unavailable", meta: peak ? `${peak.category} at ${formatTimestamp(peak.time)}` : "Unavailable" },
                { label: "+24H AVG AQI", val: w.next_24h?.avg_aqi !== null && w.next_24h?.avg_aqi !== undefined ? String(w.next_24h.avg_aqi) : "Data unavailable", meta: w.next_24h?.category ? `${w.next_24h.category} (Range ${w.next_24h.min_aqi}-${w.next_24h.max_aqi})` : "Unavailable" },
                { label: "+24-48H AVG AQI", val: w.hours_24_48?.avg_aqi !== null && w.hours_24_48?.avg_aqi !== undefined ? String(w.hours_24_48.avg_aqi) : "Data unavailable", meta: w.hours_24_48?.category ? `${w.hours_24_48.category} (Range ${w.hours_24_48.min_aqi}-${w.hours_24_48.max_aqi})` : "Unavailable" },
                { label: "+48-72H AVG AQI", val: w.hours_48_72?.avg_aqi !== null && w.hours_48_72?.avg_aqi !== undefined ? String(w.hours_48_72.avg_aqi) : "Data unavailable", meta: w.hours_48_72?.category ? `${w.hours_48_72.category} (Range ${w.hours_48_72.min_aqi}-${w.hours_48_72.max_aqi})` : "Unavailable" },
            ];
            cards.forEach((c) => {
                const card = el("div", "kpi-card");
                card.appendChild(el("div", "kpi-header")).appendChild(el("span", "card-label", c.label));
                card.appendChild(el("div", "kpi-value", c.val));
                card.appendChild(el("div", "kpi-meta", c.meta));
                kpiRoot.appendChild(card);
            });
        }

        document.querySelectorAll("[data-forecast-metric]").forEach((btn) => {
            btn.onclick = () => {
                document.querySelectorAll("[data-forecast-metric]").forEach((b) => b.classList.remove("active"));
                btn.classList.add("active");
                activeForecastMetric = btn.dataset.forecastMetric;
                renderForecastMetricChart();
            };
        });
        renderForecastMetricChart();

        if (tbody) {
            tbody.replaceChildren();
            (fc.hourly || []).slice(0, 24).forEach((row) => {
                const tr = el("tr");
                tr.appendChild(el("td", "", formatTimestamp(row.time)));
                tr.appendChild(el("td", "", row.cpcb_naqi !== null ? `${row.cpcb_naqi} (${row.category})` : "Data unavailable"));
                tr.appendChild(el("td", "", formatNum(row.pm25, "µg/m³")));
                tr.appendChild(el("td", "", formatNum(row.pm10, "µg/m³")));
                tr.appendChild(el("td", "", formatNum(row.no2, "µg/m³")));
                tr.appendChild(el("td", "", formatNum(row.o3, "µg/m³")));
                tr.appendChild(el("td", "", formatNum(row.wind_speed_kmh, "km/h")));
                tr.appendChild(el("td", "", formatNum(row.boundary_layer_height_m, "m")));
                tbody.appendChild(tr);
            });
        }
    } catch (err) {
        updateTopbarApiStatus(false, "Forecast unavailable");
        renderLineChart(document.getElementById("aqiForecastChart"), [], activeForecastMetric, "72-Hour Forecast", "");
    }
}

/* =========================================================
   PAGE: ALERTS & GRAP (alerts.html)
========================================================= */
async function loadAlertsPage(forceRefresh) {
    const kpiRoot = document.getElementById("alertsKpiGrid");
    const tbody = document.getElementById("alertsTableBody");
    const hero = document.getElementById("alertsHeroCard");

    try {
        const data = await fetchApi("/system/alerts", { forceRefresh });
        const grap = data.regional_grap || {};
        const highest = data.highest_city;
        updateTopbarApiStatus(true, `Alerts checked`);

        if (kpiRoot) {
            kpiRoot.replaceChildren();
            [
                { label: "REGIONAL GRAP STAGE", val: grap.stage || "Data unavailable", meta: grap.label || "Unavailable" },
                { label: "HIGHEST NCR AQI", val: highest ? `${highest.city}: ${highest.aqi}` : "Data unavailable", meta: highest ? `${highest.category} • ${formatTimestamp(highest.observed_at)}` : "Unavailable" },
                { label: "CITIES ABOVE AQI 200", val: String(data.active_alert_count ?? 0), meta: "Out of 5 NCR cities" },
            ].forEach((k) => {
                const c = el("div", "kpi-card");
                c.appendChild(el("div", "kpi-header")).appendChild(el("span", "card-label", k.label));
                c.appendChild(el("div", "kpi-value", k.val));
                c.appendChild(el("div", "kpi-meta", k.meta));
                kpiRoot.appendChild(c);
            });
        }

        if (hero) {
            hero.replaceChildren();
            hero.appendChild(el("div", "card-label", `GRAP ASSESSMENT • ${grap.stage || "UNAVAILABLE"}`));
            hero.appendChild(el("h2", "card-title", grap.label || "Data unavailable"));
            hero.appendChild(el("p", "", grap.action_summary || "Data unavailable"));
        }

        if (tbody) {
            tbody.replaceChildren();
            (data.alerts || []).forEach((a) => {
                const tr = el("tr");
                tr.appendChild(el("td", "", "")).appendChild(el("strong", "", a.city));
                tr.appendChild(el("td", "", a.aqi !== null && a.aqi !== undefined ? String(a.aqi) : "Data unavailable"));
                tr.appendChild(el("td", "", a.category || "Data unavailable"));
                const stTd = el("td");
                stTd.appendChild(el("span", categoryStatusClass(a.severity), a.grap_stage || "Data unavailable"));
                tr.appendChild(stTd);
                tr.appendChild(el("td", "", a.prominent_pollutant || "Data unavailable"));
                tr.appendChild(el("td", "", a.station_display || a.source || "Data unavailable"));
                tr.appendChild(el("td", "", formatTimestamp(a.observed_at)));
                tbody.appendChild(tr);
            });
        }
    } catch (err) {
        updateTopbarApiStatus(false, "Alerts unavailable");
        if (tbody) tbody.replaceChildren(el("tr", "", "Data unavailable"));
    }
}

/* =========================================================
   PAGE: FIRE & PLUME (fire-plume.html)
========================================================= */
async function loadFirePage(forceRefresh) {
    const kpiRoot = document.getElementById("fireKpiGrid");
    const listRoot = document.getElementById("fireEventsContainer");
    const metaRoot = document.getElementById("fireMetaBar");

    const [fireRes, wxRes] = await Promise.allSettled([
        fetchApi("/fire/", { forceRefresh }),
        fetchApi("/weather/?city=delhi", { forceRefresh }),
    ]);

    if (fireRes.status === "fulfilled") {
        const f = fireRes.value;
        const firms = f.firms || {};
        const eonet = f.eonet || {};
        const wx = wxRes.status === "fulfilled" ? wxRes.value : null;
        updateTopbarApiStatus(true, `Fire checked`);

        if (metaRoot) {
            metaRoot.replaceChildren();
            metaRoot.appendChild(createFreshnessBadge(f.freshness));
            metaRoot.appendChild(el("span", "", `Region: ${f.region} • Checked: ${formatTimestamp(f.observed_at)}`));
        }

        if (kpiRoot) {
            kpiRoot.replaceChildren();
            [
                {
                    label: "NASA FIRMS HOTSPOTS",
                    val: firms.available ? String(firms.hotspot_count) : "Data unavailable",
                    meta: firms.available ? `${firms.source} (Total FRP: ${firms.total_frp_mw} MW)` : (firms.reason || "FIRMS_MAP_KEY not configured"),
                },
                {
                    label: "NASA EONET WILDFIRES",
                    val: eonet.available ? String(eonet.event_count) : "Data unavailable",
                    meta: eonet.available ? "Open North India wildfire events (live NASA EONET)" : (eonet.reason || "Unavailable"),
                },
                {
                    label: "DELHI WIND SPEED",
                    val: wx ? formatNum(wx.wind_speed, "km/h") : "Data unavailable",
                    meta: wx ? `Direction: ${formatNum(wx.wind_direction_deg, "°")} • ${formatTimestamp(wx.observed_at)}` : "Unavailable",
                },
            ].forEach((k) => {
                const c = el("div", "kpi-card");
                c.appendChild(el("div", "kpi-header")).appendChild(el("span", "card-label", k.label));
                c.appendChild(el("div", "kpi-value", k.val));
                c.appendChild(el("div", "kpi-meta", k.meta));
                kpiRoot.appendChild(c);
            });
        }

        if (listRoot) {
            listRoot.replaceChildren();
            const eonetEvents = eonet.events || [];
            const firmsHotspots = firms.hotspots || [];
            if (!eonetEvents.length && !firmsHotspots.length) {
                listRoot.appendChild(
                    el(
                        "p",
                        "",
                        firms.available
                            ? `0 NASA FIRMS hotspots and ${eonetEvents.length} NASA EONET open wildfires detected in North India bbox.`
                            : `NASA EONET reports ${eonetEvents.length} open wildfire events in North India bbox. NASA FIRMS thermal pixel hotspots: Data unavailable (${firms.reason}).`,
                    ),
                );
            } else {
                firmsHotspots.slice(0, 25).forEach((hp) => {
                    const row = el("div", "metric-row");
                    row.appendChild(el("span", "", `FIRMS ${hp.acq_date} ${hp.acq_time} (${hp.latitude}, ${hp.longitude})`));
                    row.appendChild(el("strong", "", `FRP ${hp.frp ?? "N/A"} MW • Conf: ${hp.confidence ?? "N/A"}`));
                    listRoot.appendChild(row);
                });
                eonetEvents.forEach((ev) => {
                    const row = el("div", "metric-row");
                    row.appendChild(el("span", "", ev.title));
                    row.appendChild(el("strong", "", formatTimestamp(ev.date)));
                    listRoot.appendChild(row);
                });
            }
        }
    } else {
        updateTopbarApiStatus(false, "Fire service unavailable");
    }
}

/* =========================================================
   PAGE: INVERSION & PBL (inversion-pbl.html)
========================================================= */
async function loadInversionPage(forceRefresh) {
    const city = getSelectedCity();
    const [pblRes, aqRes] = await Promise.allSettled([
        fetchApi(`/weather/inversion-pbl?city=${city}`, { forceRefresh }),
        fetchApi(`/aqi/?city=${city}`, { forceRefresh }),
    ]);

    const kpiRoot = document.getElementById("pblKpiGrid");
    const chartRoot = document.getElementById("pblChart");
    const metaRoot = document.getElementById("pblMetaBar");

    if (pblRes.status === "fulfilled") {
        const pbl = pblRes.value;
        const cur = pbl.current || {};
        const aq = aqRes.status === "fulfilled" ? aqRes.value : null;
        updateTopbarApiStatus(true, `${pbl.city}: ${formatTimestamp(pbl.observed_at)}`);

        if (metaRoot) {
            metaRoot.replaceChildren();
            metaRoot.appendChild(createFreshnessBadge(pbl.freshness));
            metaRoot.appendChild(el("span", "", `Source: ${pbl.source} • Observed: ${formatTimestamp(pbl.observed_at)} (${pbl.timezone})`));
        }

        if (kpiRoot) {
            kpiRoot.replaceChildren();
            [
                { label: "BOUNDARY LAYER HEIGHT", val: formatNum(cur.boundary_layer_height_m, "m"), meta: cur.shallow_boundary_layer ? "Shallow mixing layer (< 300 m)" : "Active boundary layer" },
                { label: "VENTILATION COEFFICIENT", val: formatNum(cur.ventilation_coefficient_m2s, "m²/s"), meta: `Status: ${cur.ventilation_status || "Data unavailable"}` },
                { label: "SURFACE WIND SPEED", val: formatNum(cur.wind_speed_ms, "m/s"), meta: `${formatNum(cur.wind_speed_kmh, "km/h")} • Pressure: ${formatNum(cur.pressure_hpa, "hPa")}` },
                { label: "TRAPPING ASSESSMENT", val: cur.trapping_risk || "Data unavailable", meta: `Temp: ${formatNum(cur.temperature_c, "°C")} • PM2.5: ${aq ? formatNum(aq.pollutants?.pm25, "µg/m³") : "Data unavailable"}` },
            ].forEach((k) => {
                const c = el("div", "kpi-card");
                c.appendChild(el("div", "kpi-header")).appendChild(el("span", "card-label", k.label));
                c.appendChild(el("div", "kpi-value", k.val));
                c.appendChild(el("div", "kpi-meta", k.meta));
                kpiRoot.appendChild(c);
            });
        }

        renderLineChart(chartRoot, pbl.hourly_pbl || [], "boundary_layer_height_m", `${pbl.city} Boundary Layer Height (Past 24H + 48H Forecast)`, "m", "#0284c7");
    } else {
        updateTopbarApiStatus(false, "PBL unavailable");
        renderLineChart(chartRoot, [], "boundary_layer_height_m", "Boundary Layer Height", "m");
    }
}

/* =========================================================
   PAGE: SOURCE ATTRIBUTION (source-attribution.html)
========================================================= */
async function loadSourceAttributionPage(forceRefresh) {
    const city = getSelectedCity();
    const [aqRes, wxRes, fireRes] = await Promise.allSettled([
        fetchApi(`/aqi/?city=${city}`, { forceRefresh }),
        fetchApi(`/weather/?city=${city}`, { forceRefresh }),
        fetchApi("/fire/", { forceRefresh }),
    ]);

    const root = document.getElementById("attributionRealRoot");
    if (!root) return;
    root.replaceChildren();

    const aq = aqRes.status === "fulfilled" ? aqRes.value : null;
    const wx = wxRes.status === "fulfilled" ? wxRes.value : null;
    const fire = fireRes.status === "fulfilled" ? fireRes.value : null;
    updateTopbarApiStatus(Boolean(aq || wx), aq ? `${aq.city}: ${formatTimestamp(aq.observed_at)}` : "Unavailable");

    const notice = el("div", "card");
    notice.appendChild(el("div", "card-label", "MODEL AVAILABILITY"));
    notice.appendChild(el("h2", "card-title", "Source Apportionment Breakdown: Data unavailable"));
    notice.appendChild(
        el(
            "p",
            "",
            "No verified real-time chemical transport or receptor source-apportionment model is connected. Rather than displaying fabricated sector percentages, only verified live pollutant, meteorological, and fire-feed indicators are shown below.",
        ),
    );
    root.appendChild(notice);

    const kpiGrid = el("div", "kpi-grid");
    [
        { label: "OBSERVED PM2.5", val: aq ? formatNum(aq.pollutants?.pm25, "µg/m³") : "Data unavailable", meta: aq ? `${aq.city} • ${aq.source}` : "Unavailable" },
        { label: "OBSERVED NO2 / SO2", val: aq ? `${formatNum(aq.pollutants?.no2, "µg/m³")} / ${formatNum(aq.pollutants?.so2, "µg/m³")}` : "Data unavailable", meta: "Combustion & industrial tracers" },
        { label: "WIND TRANSPORT", val: wx ? `${formatNum(wx.wind_speed, "km/h")} @ ${formatNum(wx.wind_direction_deg, "°")}` : "Data unavailable", meta: wx ? wx.source : "Unavailable" },
        { label: "UPWIND FIRE SIGNALS", val: fire?.firms?.available ? `${fire.firms.hotspot_count} FIRMS` : `EONET: ${fire?.eonet?.event_count ?? "Data unavailable"}`, meta: fire?.firms?.available ? "NASA FIRMS live" : "FIRMS_MAP_KEY not configured" },
    ].forEach((k) => {
        const c = el("div", "kpi-card");
        c.appendChild(el("div", "kpi-header")).appendChild(el("span", "card-label", k.label));
        c.appendChild(el("div", "kpi-value", k.val));
        c.appendChild(el("div", "kpi-meta", k.meta));
        kpiGrid.appendChild(c);
    });
    root.appendChild(kpiGrid);
}

/* =========================================================
   PAGE: SCENARIO SIMULATOR (scenario-simulator.html)
========================================================= */
async function loadScenarioPage(forceRefresh) {
    const city = getSelectedCity();
    const basePm25El = document.getElementById("simBaselinePm25");
    const baseAqiEl = document.getElementById("simBaselineAqi");
    const simPm25El = document.getElementById("simProjectedPm25");
    const simAqiEl = document.getElementById("simProjectedAqi");
    const metaEl = document.getElementById("simMetaBar");

    const sliders = Array.from(document.querySelectorAll(".sim-reduction-slider"));
    let baseline = null;

    function recalc() {
        if (!baseline || baseline.pollutants?.pm25 === null || baseline.pollutants?.pm25 === undefined) {
            if (basePm25El) basePm25El.textContent = "Data unavailable";
            if (baseAqiEl) baseAqiEl.textContent = "Data unavailable";
            if (simPm25El) simPm25El.textContent = "Data unavailable";
            if (simAqiEl) simAqiEl.textContent = "Data unavailable";
            return;
        }
        const avgSlider = sliders.length
            ? sliders.reduce((acc, s) => acc + Number(s.value || 0), 0) / sliders.length
            : 0;
        // Transparent user sensitivity calculation anchored on live API baseline
        const factor = Math.max(0.1, 1 - (avgSlider / 100) * 0.5);
        const basePm = Number(baseline.pollutants.pm25);
        const estPm = (basePm * factor).toFixed(1);
        const baseAqi = baseline.aqi;
        const estAqi = baseAqi !== null && baseAqi !== undefined ? Math.round(Number(baseAqi) * factor) : null;

        if (basePm25El) basePm25El.textContent = `${basePm} µg/m³`;
        if (baseAqiEl) baseAqiEl.textContent = baseAqi !== null ? `${baseAqi} (${baseline.category})` : "Data unavailable";
        if (simPm25El) simPm25El.textContent = `${estPm} µg/m³ (What-if estimate)`;
        if (simAqiEl) simAqiEl.textContent = estAqi !== null ? `${estAqi} (Sensitivity only)` : "Data unavailable";
    }

    sliders.forEach((s) => {
        s.oninput = () => {
            const out = document.getElementById(`${s.id}Val`);
            if (out) out.textContent = `${s.value}%`;
            recalc();
        };
    });

    try {
        baseline = await fetchApi(`/aqi/?city=${city}`, { forceRefresh });
        updateTopbarApiStatus(true, `${baseline.city}: ${formatTimestamp(baseline.observed_at)}`);
        renderMetaBar(metaEl, baseline);
    } catch (err) {
        updateTopbarApiStatus(false, "Baseline unavailable");
        renderMetaBar(metaEl, null);
    }
    recalc();
}

/* =========================================================
   PAGE: SYSTEM HEALTH (system-health.html)
========================================================= */
async function loadSystemHealthPage(forceRefresh) {
    const grid = document.getElementById("systemHealthGrid");
    const envBody = document.getElementById("envKeysTableBody");
    try {
        const h = await fetchApi("/system/health", { forceRefresh });
        updateTopbarApiStatus(true, `Checked: ${formatTimestamp(h.checked_at)}`);

        if (grid) {
            grid.replaceChildren();
            Object.values(h.services || {}).forEach((svc) => {
                const card = el("div", "service-card");
                const head = el("div", "service-card-header");
                head.appendChild(el("div", "service-icon")).appendChild(el("i", "fa-solid fa-server"));
                const ok = svc.status === "online" || svc.status === "available";
                head.appendChild(el("span", ok ? "status-online" : "status-warning", svc.status));
                card.appendChild(head);
                card.appendChild(el("strong", "", svc.name));
                card.appendChild(el("span", "", svc.detail || (svc.observed_at ? `Observed: ${formatTimestamp(svc.observed_at)}` : (svc.date_range ? `${svc.date_range.start} → ${svc.date_range.end}` : "Status verified"))));
                grid.appendChild(card);
            });
        }

        if (envBody) {
            envBody.replaceChildren();
            Object.entries(h.env_keys_configured || {}).forEach(([keyName, isSet]) => {
                const tr = el("tr");
                tr.appendChild(el("td", "", keyName));
                const td = el("td");
                td.appendChild(el("span", isSet ? "status-online" : "status-warning", isSet ? "Configured in backend .env" : "Not configured"));
                tr.appendChild(td);
                envBody.appendChild(tr);
            });
        }
    } catch (err) {
        updateTopbarApiStatus(false, "Health unavailable");
        if (grid) grid.replaceChildren(el("div", "unavailable-text", "Data unavailable — FastAPI backend unreachable."));
    }
}

/* =========================================================
   PAGE: VALIDATION & HISTORICAL (valid.html)
========================================================= */
async function loadValidationPage(forceRefresh) {
    const kpiRoot = document.getElementById("validationKpiGrid");
    const tbody = document.getElementById("validationStatsBody");
    const metaRoot = document.getElementById("validationMetaBar");

    try {
        const v = await fetchApi("/system/validation", { forceRefresh });
        const hist = v.historical_baseline || {};
        const live = v.current_delhi_observation || {};
        updateTopbarApiStatus(true, "Validation loaded");

        if (metaRoot) {
            metaRoot.replaceChildren();
            metaRoot.appendChild(createFreshnessBadge("historical"));
            metaRoot.appendChild(
                el(
                    "span",
                    "",
                    hist.available
                        ? `Archived CPCB Dataset: ${hist.station_name} (${hist.record_count} rows, ${hist.date_range.start} → ${hist.date_range.end})`
                        : "Historical dataset unavailable",
                ),
            );
        }

        if (kpiRoot) {
            kpiRoot.replaceChildren();
            [
                { label: "ARCHIVED CPCB RECORDS", val: hist.available ? String(hist.record_count) : "Data unavailable", meta: hist.station_name || "ITO, Delhi - CPCB" },
                { label: "HISTORICAL MEAN PM2.5", val: formatNum(hist.summary_stats?.pm25?.mean, "µg/m³"), meta: "2024-2025 ITO CPCB Archive" },
                { label: "CURRENT LIVE DELHI PM2.5", val: formatNum(live.pollutants?.pm25, "µg/m³"), meta: `${live.source || "Data unavailable"} • ${formatTimestamp(live.observed_at)}` },
                { label: "PAIRED FORECAST RMSE / R²", val: "Data unavailable", meta: "Requires archived forecast run pairs" },
            ].forEach((k) => {
                const c = el("div", "kpi-card");
                c.appendChild(el("div", "kpi-header")).appendChild(el("span", "card-label", k.label));
                c.appendChild(el("div", "kpi-value", k.val));
                c.appendChild(el("div", "kpi-meta", k.meta));
                kpiRoot.appendChild(c);
            });
        }

        if (tbody && hist.summary_stats) {
            tbody.replaceChildren();
            Object.entries(hist.summary_stats).forEach(([pollutant, st]) => {
                const tr = el("tr");
                tr.appendChild(el("td", "", pollutant.toUpperCase()));
                tr.appendChild(el("td", "", String(st.count)));
                tr.appendChild(el("td", "", String(st.mean ?? "Data unavailable")));
                tr.appendChild(el("td", "", String(st.min ?? "Data unavailable")));
                tr.appendChild(el("td", "", String(st.max ?? "Data unavailable")));
                tr.appendChild(el("td", "", String(live.pollutants?.[pollutant] ?? "Data unavailable")));
                tbody.appendChild(tr);
            });
        }
    } catch (err) {
        updateTopbarApiStatus(false, "Validation unavailable");
    }
}

/* =========================================================
   PAGE: SETTINGS (settings.html)
========================================================= */
async function loadSettingsPage(forceRefresh) {
    const clearBtn = document.getElementById("clearBackendCacheBtn");
    const statusBox = document.getElementById("settingsBackendStatus");
    if (clearBtn) {
        clearBtn.onclick = async () => {
            try {
                const res = await fetchApi("/system/cache/clear", { method: "POST" });
                if (statusBox) statusBox.textContent = `Cache cleared (${res.entries_removed} entries removed).`;
            } catch (err) {
                if (statusBox) statusBox.textContent = "Failed to clear cache — backend unreachable.";
            }
        };
    }
    try {
        const h = await fetchApi("/system/health", { forceRefresh });
        updateTopbarApiStatus(true, `Checked: ${formatTimestamp(h.checked_at)}`);
        if (statusBox) {
            const keys = Object.entries(h.env_keys_configured || {})
                .map(([k, v]) => `${k}: ${v ? "Set" : "Not set"}`)
                .join(" | ");
            statusBox.textContent = `Backend Online • Keys in backend/.env -> ${keys}`;
        }
    } catch (err) {
        updateTopbarApiStatus(false, "Backend offline");
        if (statusBox) statusBox.textContent = "Backend unreachable.";
    }
}

async function refreshCurrentPage(forceRefresh = false) {
    if (isRefreshing) return;
    setLoadingState(true);
    try {
        const page = getCurrentPageName();
        if (page === "index.html" || page === "") await loadIndexPage(forceRefresh);
        else if (page === "pollutants.html") await loadPollutantsPage(forceRefresh);
        else if (page === "hotspots.html") await loadHotspotsPage(forceRefresh);
        else if (page === "aqi-forecast.html") await loadForecastPage(forceRefresh);
        else if (page === "alerts.html") await loadAlertsPage(forceRefresh);
        else if (page === "fire-plume.html") await loadFirePage(forceRefresh);
        else if (page === "inversion-pbl.html") await loadInversionPage(forceRefresh);
        else if (page === "source-attribution.html") await loadSourceAttributionPage(forceRefresh);
        else if (page === "scenario-simulator.html") await loadScenarioPage(forceRefresh);
        else if (page === "system-health.html") await loadSystemHealthPage(forceRefresh);
        else if (page === "valid.html") await loadValidationPage(forceRefresh);
        else if (page === "settings.html") await loadSettingsPage(forceRefresh);
    } finally {
        setLoadingState(false);
    }
}

document.addEventListener("DOMContentLoaded", () => {
    setupSidebar();
    setupTopbarControls((force) => refreshCurrentPage(force));
    refreshCurrentPage(false);
    window.setInterval(() => refreshCurrentPage(false), REFRESH_INTERVAL_MS);
});
