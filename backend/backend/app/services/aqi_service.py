from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import requests

from app.core.cache import cached_call
from app.core.config import (
    NCR_CITIES,
    REQUEST_TIMEOUT,
    USER_AGENT,
    CitySpec,
    get_env,
    resolve_city,
)
from app.services.naqi import compute_cpcb_naqi, get_cpcb_category, get_grap_stage


class AirQualityServiceError(Exception):
    pass


def _safe_float(value: Any) -> float | None:
    if value is None or value == "" or value == "NA":
        return None
    try:
        num = float(value)
        if num != num:  # NaN check
            return None
        return round(num, 2)
    except (TypeError, ValueError):
        return None


def _now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _http_get_json(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    req_headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)
    response = requests.get(
        url,
        params=params,
        headers=req_headers,
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError("Expected JSON object response.")
    return payload


def _fetch_open_meteo_raw(city: CitySpec) -> dict[str, Any]:
    return _http_get_json(
        "https://air-quality-api.open-meteo.com/v1/air-quality",
        params={
            "latitude": city.latitude,
            "longitude": city.longitude,
            "current": (
                "pm10,pm2_5,carbon_monoxide,nitrogen_dioxide,"
                "sulphur_dioxide,ozone,us_aqi,european_aqi"
            ),
            "hourly": (
                "pm10,pm2_5,carbon_monoxide,nitrogen_dioxide,"
                "sulphur_dioxide,ozone,us_aqi,european_aqi"
            ),
            "past_days": 2,
            "forecast_days": 3,
            "timezone": "Asia/Kolkata",
        },
    )


def _parse_open_meteo_current(city: CitySpec, payload: dict[str, Any]) -> dict[str, Any]:
    current = payload.get("current")
    if not isinstance(current, dict) or not current.get("time"):
        return {
            "available": False,
            "provider": "Open-Meteo Air Quality (Copernicus CAMS)",
            "reason": "Provider returned no current observations.",
        }

    pm25 = _safe_float(current.get("pm2_5"))
    pm10 = _safe_float(current.get("pm10"))
    no2 = _safe_float(current.get("nitrogen_dioxide"))
    so2 = _safe_float(current.get("sulphur_dioxide"))
    co_ug = _safe_float(current.get("carbon_monoxide"))
    co_mg = round(co_ug / 1000.0, 3) if co_ug is not None else None
    o3 = _safe_float(current.get("ozone"))
    us_aqi = current.get("us_aqi")
    eu_aqi = current.get("european_aqi")

    naqi_info = compute_cpcb_naqi(
        pm25=pm25,
        pm10=pm10,
        no2=no2,
        so2=so2,
        co_mg=co_mg,
        o3=o3,
    )

    grid_lat = payload.get("latitude", city.latitude)
    grid_lon = payload.get("longitude", city.longitude)

    return {
        "available": True,
        "provider": "Open-Meteo Air Quality (Copernicus CAMS)",
        "source_kind": "atmospheric_analysis",
        "grid_coordinates": {"latitude": round(float(grid_lat), 4), "longitude": round(float(grid_lon), 4)},
        "observed_at": str(current["time"]),
        "timezone": payload.get("timezone", "Asia/Kolkata"),
        "freshness": "latest_available",
        "us_aqi": int(us_aqi) if us_aqi is not None else None,
        "european_aqi": int(eu_aqi) if eu_aqi is not None else None,
        "cpcb_naqi": naqi_info["aqi"],
        "cpcb_category": naqi_info["category"],
        "prominent_pollutant": naqi_info["prominent_pollutant"],
        "pollutants": {
            "pm25": pm25,
            "pm10": pm10,
            "no2": no2,
            "so2": so2,
            "co_mgm3": co_mg,
            "co_ugm3": co_ug,
            "o3": o3,
        },
        "reason": None,
    }


def _fetch_cpcb_datagov(city: CitySpec) -> dict[str, Any]:
    api_key = get_env("DATA_GOV_API_KEY")
    if not api_key:
        return {
            "available": False,
            "configured": False,
            "provider": "CPCB (data.gov.in OGD)",
            "reason": "DATA_GOV_API_KEY not configured in backend/.env",
        }

    records: list[dict[str, Any]] = []
    for alias in city.cpcb_city_aliases:
        try:
            payload = _http_get_json(
                "https://api.data.gov.in/resource/3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69",
                params={
                    "api-key": api_key,
                    "format": "json",
                    "limit": 200,
                    "filters[city]": alias.title(),
                },
            )
            batch = payload.get("records")
            if isinstance(batch, list):
                records.extend(batch)
        except Exception as exc:
            return {
                "available": False,
                "configured": True,
                "provider": "CPCB (data.gov.in OGD)",
                "reason": f"CPCB data.gov.in request failed: {exc}",
            }
        if records:
            break

    if not records:
        return {
            "available": False,
            "configured": True,
            "provider": "CPCB (data.gov.in OGD)",
            "reason": f"No CPCB records returned for {city.name}.",
        }

    stations: dict[str, dict[str, Any]] = {}
    pollutant_map = {
        "PM2.5": "pm25",
        "PM10": "pm10",
        "NO2": "no2",
        "SO2": "so2",
        "CO": "co_mgm3",
        "OZONE": "o3",
        "O3": "o3",
    }

    for rec in records:
        st_name = str(rec.get("station") or "").strip()
        if not st_name:
            continue
        bucket = stations.setdefault(
            st_name,
            {
                "station_name": st_name,
                "observed_at": rec.get("last_update"),
                "pollutants": {},
            },
        )
        pid = str(rec.get("pollutant_id") or "").strip().upper()
        key = pollutant_map.get(pid)
        val = _safe_float(rec.get("avg_value"))
        if key and val is not None:
            bucket["pollutants"][key] = val
        if rec.get("last_update"):
            bucket["observed_at"] = rec.get("last_update")

    if not stations:
        return {
            "available": False,
            "configured": True,
            "provider": "CPCB (data.gov.in OGD)",
            "reason": f"No usable station measurements returned for {city.name}.",
        }

    # Pick station with richest pollutant coverage
    best_station = max(stations.values(), key=lambda s: len(s["pollutants"]))
    p = best_station["pollutants"]
    naqi = compute_cpcb_naqi(
        pm25=p.get("pm25"),
        pm10=p.get("pm10"),
        no2=p.get("no2"),
        so2=p.get("so2"),
        co_mg=p.get("co_mgm3"),
        o3=p.get("o3"),
    )

    return {
        "available": True,
        "configured": True,
        "provider": "CPCB (data.gov.in OGD)",
        "source_kind": "ground_station",
        "station_name": best_station["station_name"],
        "observed_at": best_station["observed_at"],
        "timezone": "Asia/Kolkata",
        "freshness": "real-time",
        "aqi": naqi["aqi"],
        "category": naqi["category"],
        "prominent_pollutant": naqi["prominent_pollutant"],
        "pollutants": {
            "pm25": p.get("pm25"),
            "pm10": p.get("pm10"),
            "no2": p.get("no2"),
            "so2": p.get("so2"),
            "co_mgm3": p.get("co_mgm3"),
            "co_ugm3": round(p["co_mgm3"] * 1000.0, 2) if p.get("co_mgm3") is not None else None,
            "o3": p.get("o3"),
        },
        "station_count": len(stations),
        "reason": None,
    }


def _fetch_openaq_v3(city: CitySpec) -> dict[str, Any]:
    api_key = get_env("OPENAQ_API_KEY")
    if not api_key:
        return {
            "available": False,
            "configured": False,
            "provider": "OpenAQ v3",
            "reason": "OPENAQ_API_KEY not configured in backend/.env",
        }

    headers = {"X-API-Key": api_key}
    try:
        loc_payload = _http_get_json(
            "https://api.openaq.org/v3/locations",
            params={
                "coordinates": f"{city.latitude},{city.longitude}",
                "radius": 15000,
                "limit": 5,
            },
            headers=headers,
        )
        locations = loc_payload.get("results") or []
        if not locations:
            return {
                "available": False,
                "configured": True,
                "provider": "OpenAQ v3",
                "reason": f"No OpenAQ v3 stations found near {city.name}.",
            }

        for loc in locations:
            loc_id = loc.get("id")
            if not loc_id:
                continue
            sensor_map = {
                s.get("id"): str((s.get("parameter") or {}).get("name") or "").lower()
                for s in (loc.get("sensors") or [])
                if s.get("id")
            }
            latest_payload = _http_get_json(
                f"https://api.openaq.org/v3/locations/{loc_id}/latest",
                headers=headers,
            )
            results = latest_payload.get("results") or []
            if not results:
                continue

            pollutants: dict[str, float | None] = {}
            latest_ts: str | None = None
            for item in results:
                param = sensor_map.get(item.get("sensorsId"), "")
                val = _safe_float(item.get("value"))
                dt = (item.get("datetime") or {}).get("local") or (item.get("datetime") or {}).get("utc")
                if dt and (latest_ts is None or str(dt) > latest_ts):
                    latest_ts = str(dt)
                if val is None:
                    continue
                if param == "pm25":
                    pollutants["pm25"] = val
                elif param == "pm10":
                    pollutants["pm10"] = val
                elif param == "no2":
                    pollutants["no2"] = val
                elif param == "so2":
                    pollutants["so2"] = val
                elif param == "co":
                    pollutants["co_ugm3"] = val
                    pollutants["co_mgm3"] = round(val / 1000.0, 3) if val > 50 else val
                elif param == "o3":
                    pollutants["o3"] = val

            if pollutants:
                naqi = compute_cpcb_naqi(
                    pm25=pollutants.get("pm25"),
                    pm10=pollutants.get("pm10"),
                    no2=pollutants.get("no2"),
                    so2=pollutants.get("so2"),
                    co_mg=pollutants.get("co_mgm3"),
                    o3=pollutants.get("o3"),
                )
                return {
                    "available": True,
                    "configured": True,
                    "provider": "OpenAQ v3",
                    "source_kind": "ground_station",
                    "station_name": loc.get("name") or f"{city.name} OpenAQ Station",
                    "observed_at": latest_ts,
                    "timezone": "Asia/Kolkata",
                    "freshness": "latest_available",
                    "aqi": naqi["aqi"],
                    "category": naqi["category"],
                    "prominent_pollutant": naqi["prominent_pollutant"],
                    "pollutants": {
                        "pm25": pollutants.get("pm25"),
                        "pm10": pollutants.get("pm10"),
                        "no2": pollutants.get("no2"),
                        "so2": pollutants.get("so2"),
                        "co_mgm3": pollutants.get("co_mgm3"),
                        "co_ugm3": pollutants.get("co_ugm3"),
                        "o3": pollutants.get("o3"),
                    },
                    "reason": None,
                }
        return {
            "available": False,
            "configured": True,
            "provider": "OpenAQ v3",
            "reason": f"OpenAQ v3 returned no recent measurements near {city.name}.",
        }
    except Exception as exc:
        return {
            "available": False,
            "configured": True,
            "provider": "OpenAQ v3",
            "reason": f"OpenAQ v3 request failed: {exc}",
        }


def _fetch_waqi(city: CitySpec) -> dict[str, Any]:
    token = get_env("WAQI_TOKEN")
    if not token:
        return {
            "available": False,
            "configured": False,
            "provider": "WAQI / AQICN",
            "reason": "WAQI_TOKEN not configured in backend/.env",
        }

    last_err = None
    for query in city.waqi_queries:
        try:
            payload = _http_get_json(
                f"https://api.waqi.info/feed/{query}/",
                params={"token": token},
            )
            if payload.get("status") != "ok":
                last_err = payload.get("data") or "Non-ok status from WAQI"
                continue
            data = payload.get("data") or {}
            iaqi = data.get("iaqi") or {}
            aqi_val = _safe_float(data.get("aqi"))
            station = (data.get("city") or {}).get("name")
            observed_at = (data.get("time") or {}).get("iso") or (data.get("time") or {}).get("s")
            return {
                "available": True,
                "configured": True,
                "provider": "WAQI / AQICN",
                "source_kind": "ground_station",
                "station_name": station or f"{city.name} WAQI Station",
                "observed_at": observed_at,
                "timezone": "Asia/Kolkata",
                "freshness": "real-time",
                "aqi": int(round(aqi_val)) if aqi_val is not None else None,
                "category": get_cpcb_category(aqi_val),
                "prominent_pollutant": str(data.get("dominentpol") or "").upper() or None,
                # Note: WAQI iaqi reports AQI sub-indices rather than raw µg/m³ for all fields
                "pollutants_are_subindices": True,
                "pollutants": {
                    "pm25": _safe_float((iaqi.get("pm25") or {}).get("v")),
                    "pm10": _safe_float((iaqi.get("pm10") or {}).get("v")),
                    "no2": _safe_float((iaqi.get("no2") or {}).get("v")),
                    "so2": _safe_float((iaqi.get("so2") or {}).get("v")),
                    "co_mgm3": _safe_float((iaqi.get("co") or {}).get("v")),
                    "co_ugm3": None,
                    "o3": _safe_float((iaqi.get("o3") or {}).get("v")),
                },
                "reason": None,
            }
        except Exception as exc:
            last_err = str(exc)

    return {
        "available": False,
        "configured": True,
        "provider": "WAQI / AQICN",
        "reason": f"WAQI feed unavailable for {city.name}: {last_err}",
    }


def _build_city_air_quality(city: CitySpec) -> dict[str, Any]:
    # 1. Try ground-station providers if configured
    station_candidates = [
        _fetch_cpcb_datagov(city),
        _fetch_openaq_v3(city),
        _fetch_waqi(city),
    ]
    ground_station = next((s for s in station_candidates if s.get("available")), None)
    if ground_station is None:
        reasons = [f"{s['provider']}: {s.get('reason')}" for s in station_candidates]
        ground_station = {
            "available": False,
            "configured": any(s.get("configured") for s in station_candidates),
            "provider": "CPCB / OpenAQ / WAQI",
            "station_name": None,
            "observed_at": None,
            "reason": " | ".join(reasons),
            "providers_checked": [
                {
                    "provider": s["provider"],
                    "configured": bool(s.get("configured")),
                    "available": False,
                    "reason": s.get("reason"),
                }
                for s in station_candidates
            ],
        }

    # 2. Fetch Open-Meteo Air Quality (real Copernicus CAMS measurements & 72h forecast)
    open_meteo_raw: dict[str, Any] | None = None
    try:
        open_meteo_raw = _fetch_open_meteo_raw(city)
        atmospheric_model = _parse_open_meteo_current(city, open_meteo_raw)
    except Exception as exc:
        atmospheric_model = {
            "available": False,
            "provider": "Open-Meteo Air Quality (Copernicus CAMS)",
            "reason": f"Open-Meteo Air Quality request failed: {exc}",
        }

    # 3. Select primary verified source (never fabricate)
    if ground_station.get("available"):
        aqi_value = ground_station.get("aqi")
        category = ground_station.get("category")
        pollutants = ground_station["pollutants"]
        source = ground_station["provider"]
        source_kind = "ground_station"
        station_name = ground_station["station_name"]
        station_display = ground_station["station_name"]
        observed_at = ground_station["observed_at"]
        freshness = ground_station["freshness"]
        aqi_scale = "CPCB NAQI" if source != "WAQI / AQICN" else "WAQI AQI"
        prominent = ground_station.get("prominent_pollutant")
    elif atmospheric_model.get("available"):
        aqi_value = atmospheric_model.get("cpcb_naqi")
        category = atmospheric_model.get("cpcb_category")
        pollutants = atmospheric_model["pollutants"]
        source = atmospheric_model["provider"]
        source_kind = "atmospheric_analysis"
        coords = atmospheric_model["grid_coordinates"]
        station_name = None
        station_display = (
            f"CAMS Model Grid ({coords['latitude']}°N, {coords['longitude']}°E) — "
            "Ground station token not configured"
        )
        observed_at = atmospheric_model["observed_at"]
        freshness = atmospheric_model["freshness"]
        aqi_scale = "CPCB NAQI (computed from CAMS pollutants)"
        prominent = atmospheric_model.get("prominent_pollutant")
    else:
        return {
            "city": city.name,
            "slug": city.slug,
            "state": city.state,
            "coordinates": {"latitude": city.latitude, "longitude": city.longitude},
            "status": "unavailable",
            "aqi": None,
            "us_aqi": None,
            "european_aqi": None,
            "aqi_scale": None,
            "category": None,
            "prominent_pollutant": None,
            "grap_stage": get_grap_stage(None),
            "pollutants": {
                "pm25": None,
                "pm10": None,
                "no2": None,
                "so2": None,
                "co_mgm3": None,
                "co_ugm3": None,
                "o3": None,
            },
            "units": {
                "pm25": "µg/m³",
                "pm10": "µg/m³",
                "no2": "µg/m³",
                "so2": "µg/m³",
                "co_mgm3": "mg/m³",
                "co_ugm3": "µg/m³",
                "o3": "µg/m³",
            },
            "source": None,
            "source_kind": "unavailable",
            "station_name": None,
            "station_display": "Data unavailable",
            "observed_at": None,
            "timezone": "Asia/Kolkata",
            "freshness": "unavailable",
            "fetched_at": _now_utc_iso(),
            "ground_station": ground_station,
            "atmospheric_model": atmospheric_model,
            "hourly_recent": [],
        }

    # Build recent 24h actual history from Open-Meteo if available (strictly <= current observed_at)
    hourly_recent: list[dict[str, Any]] = []
    if open_meteo_raw and isinstance(open_meteo_raw.get("hourly"), dict):
        hourly = open_meteo_raw["hourly"]
        times = hourly.get("time") or []
        current_time = (open_meteo_raw.get("current") or {}).get("time") or ""
        pm25_list = hourly.get("pm2_5") or []
        pm10_list = hourly.get("pm10") or []
        no2_list = hourly.get("nitrogen_dioxide") or []
        so2_list = hourly.get("sulphur_dioxide") or []
        co_list = hourly.get("carbon_monoxide") or []
        o3_list = hourly.get("ozone") or []
        us_aqi_list = hourly.get("us_aqi") or []

        past_indices = [i for i, t in enumerate(times) if not current_time or t <= current_time]
        for i in past_indices[-24:]:
            h_pm25 = _safe_float(pm25_list[i]) if i < len(pm25_list) else None
            h_pm10 = _safe_float(pm10_list[i]) if i < len(pm10_list) else None
            h_no2 = _safe_float(no2_list[i]) if i < len(no2_list) else None
            h_so2 = _safe_float(so2_list[i]) if i < len(so2_list) else None
            h_co_ug = _safe_float(co_list[i]) if i < len(co_list) else None
            h_co_mg = round(h_co_ug / 1000.0, 3) if h_co_ug is not None else None
            h_o3 = _safe_float(o3_list[i]) if i < len(o3_list) else None
            h_naqi = compute_cpcb_naqi(
                pm25=h_pm25, pm10=h_pm10, no2=h_no2, so2=h_so2, co_mg=h_co_mg, o3=h_o3
            )
            hourly_recent.append(
                {
                    "time": times[i],
                    "pm25": h_pm25,
                    "pm10": h_pm10,
                    "no2": h_no2,
                    "so2": h_so2,
                    "co_mgm3": h_co_mg,
                    "o3": h_o3,
                    "cpcb_naqi": h_naqi["aqi"],
                    "us_aqi": us_aqi_list[i] if i < len(us_aqi_list) else None,
                    "freshness": "historical_recent",
                }
            )

    return {
        "city": city.name,
        "slug": city.slug,
        "state": city.state,
        "coordinates": {"latitude": city.latitude, "longitude": city.longitude},
        "status": "available",
        "aqi": aqi_value,
        "us_aqi": atmospheric_model.get("us_aqi") if atmospheric_model.get("available") else None,
        "european_aqi": atmospheric_model.get("european_aqi") if atmospheric_model.get("available") else None,
        "aqi_scale": aqi_scale,
        "category": category,
        "prominent_pollutant": prominent,
        "grap_stage": get_grap_stage(aqi_value),
        "pollutants": pollutants,
        "units": {
            "pm25": "µg/m³",
            "pm10": "µg/m³",
            "no2": "µg/m³",
            "so2": "µg/m³",
            "co_mgm3": "mg/m³",
            "co_ugm3": "µg/m³",
            "o3": "µg/m³",
        },
        "source": source,
        "source_kind": source_kind,
        "station_name": station_name,
        "station_display": station_display,
        "observed_at": observed_at,
        "timezone": "Asia/Kolkata",
        "freshness": freshness,
        "fetched_at": _now_utc_iso(),
        "ground_station": ground_station,
        "atmospheric_model": atmospheric_model,
        "hourly_recent": hourly_recent,
    }


def get_city_air_quality(city: str | None = None, *, force_refresh: bool = False) -> dict[str, Any]:
    spec = resolve_city(city)
    data, cache_hit = cached_call(
        f"aqi:{spec.slug}",
        lambda: _build_city_air_quality(spec),
        force_refresh=force_refresh,
    )
    return {**data, "cache_hit": cache_hit}


def get_ncr_air_quality(*, force_refresh: bool = False) -> dict[str, Any]:
    cities_data: list[dict[str, Any]] = []
    for slug in NCR_CITIES:
        cities_data.append(get_city_air_quality(slug, force_refresh=force_refresh))

    available = [c for c in cities_data if c.get("status") == "available" and c.get("aqi") is not None]
    highest = max(available, key=lambda c: c["aqi"]) if available else None

    return {
        "region": "Delhi NCR",
        "city_count": len(cities_data),
        "available_count": len(available),
        "highest_aqi_city": {
            "city": highest["city"],
            "aqi": highest["aqi"],
            "category": highest["category"],
            "observed_at": highest["observed_at"],
            "source": highest["source"],
        }
        if highest
        else None,
        "fetched_at": _now_utc_iso(),
        "cities": cities_data,
    }
