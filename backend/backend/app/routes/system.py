from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Query

from app.core.cache import clear_cache
from app.core.config import get_env
from app.services.aqi_service import get_city_air_quality, get_ncr_air_quality
from app.services.fire_service import get_fire_status
from app.services.historical_service import get_historical_cpcb_summary
from app.services.weather_service import WeatherServiceError, get_current_weather

router = APIRouter(prefix="/system", tags=["System & Alerts"])


@router.get("/alerts")
def get_alerts(refresh: bool = Query(default=False)):
    ncr = get_ncr_air_quality(force_refresh=refresh)
    alerts: list[dict[str, Any]] = []

    for c in ncr["cities"]:
        aqi = c.get("aqi")
        grap = c.get("grap_stage") or {}
        if c.get("status") != "available" or aqi is None:
            alerts.append(
                {
                    "city": c["city"],
                    "aqi": None,
                    "category": None,
                    "grap_stage": None,
                    "severity": "unavailable",
                    "observed_at": None,
                    "source": None,
                    "message": f"{c['city']}: Air quality data unavailable.",
                }
            )
            continue

        alerts.append(
            {
                "city": c["city"],
                "aqi": aqi,
                "category": c.get("category"),
                "prominent_pollutant": c.get("prominent_pollutant"),
                "grap_stage": grap.get("stage"),
                "grap_label": grap.get("label"),
                "severity": grap.get("severity"),
                "observed_at": c.get("observed_at"),
                "freshness": c.get("freshness"),
                "source": c.get("source"),
                "station_display": c.get("station_display"),
                "message": grap.get("action_summary"),
            }
        )

    highest = ncr.get("highest_aqi_city")
    from app.services.naqi import get_grap_stage

    regional_grap = get_grap_stage(highest["aqi"]) if highest else get_grap_stage(None)
    active_alert_count = sum(1 for a in alerts if a["severity"] in ("warning", "critical"))

    return {
        "region": "Delhi NCR",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "regional_grap": regional_grap,
        "highest_city": highest,
        "active_alert_count": active_alert_count,
        "alerts": alerts,
    }


@router.get("/health")
def get_system_health(refresh: bool = Query(default=False)):
    # Weather check
    try:
        wx = get_current_weather("delhi", force_refresh=refresh)
        weather_service = {
            "name": "Open-Meteo Weather & PBL",
            "status": "online",
            "observed_at": wx.get("observed_at"),
            "cache_hit": wx.get("cache_hit"),
        }
    except WeatherServiceError as exc:
        weather_service = {"name": "Open-Meteo Weather & PBL", "status": "unavailable", "detail": str(exc)}

    # Air quality check
    delhi_aq = get_city_air_quality("delhi", force_refresh=refresh)
    om_model = delhi_aq.get("atmospheric_model") or {}
    gs = delhi_aq.get("ground_station") or {}
    providers_checked = gs.get("providers_checked") or []

    # Fire check
    fire = get_fire_status(days=1, force_refresh=refresh)
    firms = fire.get("firms") or {}
    eonet = fire.get("eonet") or {}

    # Historical dataset check
    hist = get_historical_cpcb_summary(force_refresh=refresh)

    return {
        "api": "online",
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "env_keys_configured": {
            "DATA_GOV_API_KEY": bool(get_env("DATA_GOV_API_KEY")),
            "OPENAQ_API_KEY": bool(get_env("OPENAQ_API_KEY")),
            "WAQI_TOKEN": bool(get_env("WAQI_TOKEN")),
            "FIRMS_MAP_KEY": bool(get_env("FIRMS_MAP_KEY")),
        },
        "services": {
            "weather": weather_service,
            "open_meteo_air_quality": {
                "name": "Open-Meteo Air Quality (Copernicus CAMS)",
                "status": "online" if om_model.get("available") else "unavailable",
                "observed_at": om_model.get("observed_at"),
                "detail": om_model.get("reason"),
            },
            "ground_stations": {
                "name": "Ground Monitoring Stations (CPCB / OpenAQ / WAQI)",
                "status": "online" if gs.get("available") else "unavailable",
                "active_provider": gs.get("provider") if gs.get("available") else None,
                "station_name": gs.get("station_name"),
                "providers": providers_checked,
            },
            "nasa_eonet": {
                "name": "NASA EONET Wildfire Events",
                "status": "online" if eonet.get("available") else "unavailable",
                "event_count": eonet.get("event_count"),
                "detail": eonet.get("reason"),
            },
            "nasa_firms": {
                "name": firms.get("source") or "NASA FIRMS",
                "status": "online" if firms.get("available") else "unavailable",
                "configured": bool(firms.get("configured")),
                "detail": firms.get("reason"),
            },
            "historical_cpcb_csv": {
                "name": hist.get("source") or "Historical CPCB CSV",
                "status": "available" if hist.get("available") else "unavailable",
                "record_count": hist.get("record_count"),
                "date_range": hist.get("date_range"),
            },
        },
    }


@router.get("/validation")
def get_validation(refresh: bool = Query(default=False)):
    hist = get_historical_cpcb_summary(force_refresh=refresh)
    live_delhi = get_city_air_quality("delhi", force_refresh=refresh)
    return {
        "region": "Delhi NCR",
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "historical_baseline": hist,
        "current_delhi_observation": {
            "status": live_delhi.get("status"),
            "source": live_delhi.get("source"),
            "source_kind": live_delhi.get("source_kind"),
            "station_display": live_delhi.get("station_display"),
            "observed_at": live_delhi.get("observed_at"),
            "freshness": live_delhi.get("freshness"),
            "aqi": live_delhi.get("aqi"),
            "category": live_delhi.get("category"),
            "pollutants": live_delhi.get("pollutants"),
        },
        "note": (
            "Live station-vs-forecast validation accuracy metrics require paired ground-station "
            "measurements and archived forecast runs. Historical CPCB statistics below are from "
            "the verified ITO, Delhi - CPCB CSV (2024-2025)."
        ),
    }


@router.post("/cache/clear")
def flush_cache():
    cleared = clear_cache()
    return {"status": "cleared", "entries_removed": cleared}
