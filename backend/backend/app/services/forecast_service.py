from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import requests

from app.core.cache import cached_call
from app.core.config import REQUEST_TIMEOUT, USER_AGENT, CitySpec, resolve_city
from app.services.naqi import compute_cpcb_naqi, get_cpcb_category


class ForecastServiceError(Exception):
    pass


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        return round(float(val), 2)
    except (TypeError, ValueError):
        return None


def _fetch_72h_forecast(city: CitySpec) -> dict[str, Any]:
    try:
        aq_resp = requests.get(
            "https://air-quality-api.open-meteo.com/v1/air-quality",
            params={
                "latitude": city.latitude,
                "longitude": city.longitude,
                "current": "pm2_5,pm10,us_aqi",
                "hourly": (
                    "pm10,pm2_5,carbon_monoxide,nitrogen_dioxide,"
                    "sulphur_dioxide,ozone,us_aqi,european_aqi"
                ),
                "forecast_days": 3,
                "timezone": "Asia/Kolkata",
            },
            headers={"Accept": "application/json", "User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        )
        aq_resp.raise_for_status()
        aq_data = aq_resp.json()

        wx_resp = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": city.latitude,
                "longitude": city.longitude,
                "hourly": (
                    "temperature_2m,relative_humidity_2m,"
                    "wind_speed_10m,boundary_layer_height"
                ),
                "forecast_days": 3,
                "timezone": "Asia/Kolkata",
            },
            headers={"Accept": "application/json", "User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        )
        wx_resp.raise_for_status()
        wx_data = wx_resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise ForecastServiceError(f"Could not fetch 72h forecast for {city.name}: {exc}") from exc

    aq_h = aq_data.get("hourly") or {}
    wx_h = wx_data.get("hourly") or {}

    times = aq_h.get("time") or []
    current_time = (aq_data.get("current") or {}).get("time") or ""

    wx_by_time: dict[str, dict[str, float | None]] = {}
    wx_times = wx_h.get("time") or []
    wx_temp = wx_h.get("temperature_2m") or []
    wx_rh = wx_h.get("relative_humidity_2m") or []
    wx_wind = wx_h.get("wind_speed_10m") or []
    wx_pbl = wx_h.get("boundary_layer_height") or []

    for idx, ts in enumerate(wx_times):
        wx_by_time[ts] = {
            "temperature_c": _safe_float(wx_temp[idx]) if idx < len(wx_temp) else None,
            "humidity_percent": _safe_float(wx_rh[idx]) if idx < len(wx_rh) else None,
            "wind_speed_kmh": _safe_float(wx_wind[idx]) if idx < len(wx_wind) else None,
            "boundary_layer_height_m": _safe_float(wx_pbl[idx]) if idx < len(wx_pbl) else None,
        }

    pm25_list = aq_h.get("pm2_5") or []
    pm10_list = aq_h.get("pm10") or []
    no2_list = aq_h.get("nitrogen_dioxide") or []
    so2_list = aq_h.get("sulphur_dioxide") or []
    co_list = aq_h.get("carbon_monoxide") or []
    o3_list = aq_h.get("ozone") or []
    us_aqi_list = aq_h.get("us_aqi") or []
    eu_aqi_list = aq_h.get("european_aqi") or []

    points: list[dict[str, Any]] = []
    for idx, ts in enumerate(times):
        if current_time and ts < current_time[:13] + ":00":
            continue
        pm25 = _safe_float(pm25_list[idx]) if idx < len(pm25_list) else None
        pm10 = _safe_float(pm10_list[idx]) if idx < len(pm10_list) else None
        no2 = _safe_float(no2_list[idx]) if idx < len(no2_list) else None
        so2 = _safe_float(so2_list[idx]) if idx < len(so2_list) else None
        co_ug = _safe_float(co_list[idx]) if idx < len(co_list) else None
        co_mg = round(co_ug / 1000.0, 3) if co_ug is not None else None
        o3 = _safe_float(o3_list[idx]) if idx < len(o3_list) else None
        naqi = compute_cpcb_naqi(
            pm25=pm25, pm10=pm10, no2=no2, so2=so2, co_mg=co_mg, o3=o3
        )
        wx_row = wx_by_time.get(ts, {})
        points.append(
            {
                "time": ts,
                "pm25": pm25,
                "pm10": pm10,
                "no2": no2,
                "so2": so2,
                "co_mgm3": co_mg,
                "o3": o3,
                "cpcb_naqi": naqi["aqi"],
                "category": naqi["category"],
                "us_aqi": us_aqi_list[idx] if idx < len(us_aqi_list) else None,
                "european_aqi": eu_aqi_list[idx] if idx < len(eu_aqi_list) else None,
                "temperature_c": wx_row.get("temperature_c"),
                "humidity_percent": wx_row.get("humidity_percent"),
                "wind_speed_kmh": wx_row.get("wind_speed_kmh"),
                "boundary_layer_height_m": wx_row.get("boundary_layer_height_m"),
                "freshness": "forecast",
            }
        )
        if len(points) >= 72:
            break

    valid_aqi_points = [p for p in points if p["cpcb_naqi"] is not None]
    peak = max(valid_aqi_points, key=lambda p: p["cpcb_naqi"]) if valid_aqi_points else None
    minimum = min(valid_aqi_points, key=lambda p: p["cpcb_naqi"]) if valid_aqi_points else None

    def _window_summary(start: int, end: int) -> dict[str, Any]:
        slice_pts = [p for p in points[start:end] if p["cpcb_naqi"] is not None]
        if not slice_pts:
            return {"avg_aqi": None, "max_aqi": None, "min_aqi": None, "category": None}
        avg_val = int(round(sum(p["cpcb_naqi"] for p in slice_pts) / len(slice_pts)))
        max_val = max(p["cpcb_naqi"] for p in slice_pts)
        min_val = min(p["cpcb_naqi"] for p in slice_pts)
        return {
            "avg_aqi": avg_val,
            "max_aqi": max_val,
            "min_aqi": min_val,
            "category": get_cpcb_category(avg_val),
        }

    return {
        "city": city.name,
        "slug": city.slug,
        "source": "Open-Meteo Air Quality (Copernicus CAMS) + Open-Meteo Weather",
        "freshness": "forecast",
        "horizon_hours": len(points),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "timezone": aq_data.get("timezone", "Asia/Kolkata"),
        "peak_forecast": {
            "aqi": peak["cpcb_naqi"],
            "category": peak["category"],
            "time": peak["time"],
            "pm25": peak["pm25"],
        }
        if peak
        else None,
        "minimum_forecast": {
            "aqi": minimum["cpcb_naqi"],
            "category": minimum["category"],
            "time": minimum["time"],
        }
        if minimum
        else None,
        "windows": {
            "next_24h": _window_summary(0, 24),
            "hours_24_48": _window_summary(24, 48),
            "hours_48_72": _window_summary(48, 72),
        },
        "hourly": points,
    }


def get_72h_forecast(city: str | None = None, *, force_refresh: bool = False) -> dict[str, Any]:
    spec = resolve_city(city)
    data, cache_hit = cached_call(
        f"forecast:{spec.slug}",
        lambda: _fetch_72h_forecast(spec),
        force_refresh=force_refresh,
    )
    return {**data, "cache_hit": cache_hit}
