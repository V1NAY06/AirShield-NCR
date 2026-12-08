from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import requests

from app.core.cache import cached_call
from app.core.config import REQUEST_TIMEOUT, USER_AGENT, CitySpec, resolve_city


class WeatherServiceError(Exception):
    pass


WEATHER_CONDITIONS = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


def _classify_ventilation(vc_m2s: float | None) -> str | None:
    if vc_m2s is None:
        return None
    if vc_m2s < 1500:
        return "Very Poor"
    if vc_m2s < 3000:
        return "Poor"
    if vc_m2s < 6000:
        return "Moderate"
    return "Good"


def _fetch_open_meteo_weather(city: CitySpec) -> dict[str, Any]:
    try:
        response = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": city.latitude,
                "longitude": city.longitude,
                "current": (
                    "temperature_2m,relative_humidity_2m,apparent_temperature,"
                    "weather_code,pressure_msl,wind_speed_10m,wind_direction_10m,precipitation"
                ),
                "hourly": (
                    "boundary_layer_height,temperature_2m,relative_humidity_2m,"
                    "wind_speed_10m,wind_direction_10m"
                ),
                "temperature_unit": "celsius",
                "wind_speed_unit": "kmh",
                "timezone": "Asia/Kolkata",
                "past_days": 1,
                "forecast_days": 2,
            },
            headers={"Accept": "application/json", "User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise WeatherServiceError(f"Could not retrieve weather for {city.name}: {exc}") from exc

    current = payload.get("current") if isinstance(payload, dict) else None
    if not isinstance(current, dict):
        raise WeatherServiceError("Weather provider returned no current observations.")

    required_fields = (
        "temperature_2m",
        "relative_humidity_2m",
        "weather_code",
        "pressure_msl",
        "wind_speed_10m",
        "time",
    )
    if any(field not in current or current[field] is None for field in required_fields):
        raise WeatherServiceError("Weather provider returned incomplete observations.")

    try:
        weather_code = int(current["weather_code"])
        temperature = float(current["temperature_2m"])
        humidity = float(current["relative_humidity_2m"])
        pressure = float(current["pressure_msl"])
        wind_speed_kmh = float(current["wind_speed_10m"])
        observed_at = str(current["time"])
    except (TypeError, ValueError) as exc:
        raise WeatherServiceError("Weather provider returned invalid observations.") from exc

    hourly = payload.get("hourly") or {}
    h_times = hourly.get("time") or []
    h_pbl = hourly.get("boundary_layer_height") or []
    h_temp = hourly.get("temperature_2m") or []
    h_rh = hourly.get("relative_humidity_2m") or []
    h_wind = hourly.get("wind_speed_10m") or []

    # Match nearest hourly PBL to current time prefix (YYYY-MM-DDTHH:00)
    current_hour_prefix = observed_at[:13] + ":00"
    current_pbl: float | None = None
    for idx, ts in enumerate(h_times):
        if ts == current_hour_prefix and idx < len(h_pbl) and h_pbl[idx] is not None:
            current_pbl = round(float(h_pbl[idx]), 1)
            break

    wind_ms = round(wind_speed_kmh / 3.6, 2)
    vc = round(current_pbl * wind_ms, 1) if current_pbl is not None else None

    hourly_series = []
    for idx, ts in enumerate(h_times):
        pbl_val = float(h_pbl[idx]) if idx < len(h_pbl) and h_pbl[idx] is not None else None
        w_kmh = float(h_wind[idx]) if idx < len(h_wind) and h_wind[idx] is not None else None
        w_ms = round(w_kmh / 3.6, 2) if w_kmh is not None else None
        vc_val = round(pbl_val * w_ms, 1) if (pbl_val is not None and w_ms is not None) else None
        hourly_series.append(
            {
                "time": ts,
                "boundary_layer_height_m": pbl_val,
                "temperature_c": float(h_temp[idx]) if idx < len(h_temp) and h_temp[idx] is not None else None,
                "humidity_percent": float(h_rh[idx]) if idx < len(h_rh) and h_rh[idx] is not None else None,
                "wind_speed_kmh": w_kmh,
                "wind_speed_ms": w_ms,
                "ventilation_coefficient_m2s": vc_val,
                "freshness": "forecast" if ts > observed_at else "latest_available",
            }
        )

    return {
        "city": city.name,
        "slug": city.slug,
        "temperature": temperature,
        "apparent_temperature": float(current["apparent_temperature"])
        if current.get("apparent_temperature") is not None
        else None,
        "humidity": humidity,
        "wind_speed": wind_speed_kmh,
        "wind_speed_ms": wind_ms,
        "wind_direction_deg": float(current["wind_direction_10m"])
        if current.get("wind_direction_10m") is not None
        else None,
        "pressure": pressure,
        "precipitation_mm": float(current["precipitation"])
        if current.get("precipitation") is not None
        else None,
        "condition": WEATHER_CONDITIONS.get(weather_code, "Unknown conditions"),
        "boundary_layer_height_m": current_pbl,
        "ventilation_coefficient_m2s": vc,
        "ventilation_status": _classify_ventilation(vc),
        "observed_at": observed_at,
        "timezone": payload.get("timezone", "Asia/Kolkata"),
        "freshness": "real-time",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "source": "Open-Meteo Weather & Boundary Layer API",
        "hourly_pbl": hourly_series,
    }


def get_current_weather(city: str | None = None, *, force_refresh: bool = False) -> dict[str, Any]:
    spec = resolve_city(city)
    data, cache_hit = cached_call(
        f"weather:{spec.slug}",
        lambda: _fetch_open_meteo_weather(spec),
        force_refresh=force_refresh,
    )
    # Return full weather without flooding callers with 72h hourly_pbl unless requested via PBL endpoint
    result = {k: v for k, v in data.items() if k != "hourly_pbl"}
    result["cache_hit"] = cache_hit
    return result


def get_inversion_pbl(city: str | None = None, *, force_refresh: bool = False) -> dict[str, Any]:
    spec = resolve_city(city)
    data, cache_hit = cached_call(
        f"weather:{spec.slug}",
        lambda: _fetch_open_meteo_weather(spec),
        force_refresh=force_refresh,
    )
    pbl_m = data.get("boundary_layer_height_m")
    wind_ms = data.get("wind_speed_ms")
    vc = data.get("ventilation_coefficient_m2s")
    shallow_pbl = pbl_m is not None and pbl_m < 300.0

    # Derive factual trapping risk purely from measured PBL & wind speed
    if pbl_m is None or wind_ms is None:
        trapping_risk = "Data unavailable"
    elif pbl_m < 200 and wind_ms < 2.0:
        trapping_risk = "High (Shallow PBL & Weak Wind)"
    elif pbl_m < 400 and wind_ms < 3.5:
        trapping_risk = "Moderate (Restricted Mixing)"
    else:
        trapping_risk = "Low to Moderate (Active Mixing)"

    return {
        "city": data["city"],
        "slug": data["slug"],
        "observed_at": data["observed_at"],
        "timezone": data["timezone"],
        "freshness": "latest_available",
        "source": "Open-Meteo Atmospheric Forecast/Analysis (ECMWF/GFS)",
        "current": {
            "boundary_layer_height_m": pbl_m,
            "temperature_c": data["temperature"],
            "humidity_percent": data["humidity"],
            "pressure_hpa": data["pressure"],
            "wind_speed_kmh": data["wind_speed"],
            "wind_speed_ms": wind_ms,
            "ventilation_coefficient_m2s": vc,
            "ventilation_status": data["ventilation_status"],
            "shallow_boundary_layer": shallow_pbl,
            "trapping_risk": trapping_risk,
        },
        "hourly_pbl": data["hourly_pbl"],
        "cache_hit": cache_hit,
    }
