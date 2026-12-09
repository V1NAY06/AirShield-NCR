from __future__ import annotations

import csv
from datetime import datetime, timezone
from io import StringIO
from typing import Any

import requests

from app.core.cache import cached_call
from app.core.config import REQUEST_TIMEOUT, USER_AGENT, get_env

# Upwind + NCR agricultural belt (Punjab, Haryana, West UP, Delhi NCR)
FIRE_BBOX = {
    "west": 74.0,
    "south": 26.5,
    "east": 79.0,
    "north": 32.0,
}


def _fetch_nasa_eonet_wildfires() -> dict[str, Any]:
    bbox_str = f"{FIRE_BBOX['west']},{FIRE_BBOX['south']},{FIRE_BBOX['east']},{FIRE_BBOX['north']}"
    try:
        resp = requests.get(
            "https://eonet.gsfc.nasa.gov/api/v3/events",
            params={"category": "wildfires", "status": "open", "bbox": bbox_str},
            headers={"Accept": "application/json", "User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        payload = resp.json()
        events = payload.get("events") or []
        parsed = []
        for ev in events:
            geom = ev.get("geometry") or []
            latest_geom = geom[-1] if geom else {}
            parsed.append(
                {
                    "id": ev.get("id"),
                    "title": ev.get("title"),
                    "date": latest_geom.get("date"),
                    "coordinates": latest_geom.get("coordinates"),
                    "link": ev.get("link"),
                }
            )
        return {
            "available": True,
            "source": "NASA EONET v3 (Open Wildfire Events)",
            "event_count": len(parsed),
            "events": parsed,
            "reason": None,
        }
    except (requests.RequestException, ValueError) as exc:
        return {
            "available": False,
            "source": "NASA EONET v3 (Open Wildfire Events)",
            "event_count": None,
            "events": [],
            "reason": f"NASA EONET request failed: {exc}",
        }


def _fetch_nasa_firms(days: int = 1) -> dict[str, Any]:
    map_key = get_env("FIRMS_MAP_KEY")
    source = get_env("FIRMS_SOURCE", "VIIRS_NOAA20_NRT") or "VIIRS_NOAA20_NRT"
    if not map_key:
        return {
            "available": False,
            "configured": False,
            "source": f"NASA FIRMS ({source})",
            "hotspot_count": None,
            "total_frp_mw": None,
            "hotspots": [],
            "reason": "FIRMS_MAP_KEY not configured in backend/.env",
        }

    area = f"{FIRE_BBOX['west']},{FIRE_BBOX['south']},{FIRE_BBOX['east']},{FIRE_BBOX['north']}"
    url = f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/{map_key}/{source}/{area}/{days}"
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        text = resp.text.strip()
        if not text or "Invalid MAP_KEY" in text:
            return {
                "available": False,
                "configured": True,
                "source": f"NASA FIRMS ({source})",
                "hotspot_count": None,
                "total_frp_mw": None,
                "hotspots": [],
                "reason": "NASA FIRMS rejected FIRMS_MAP_KEY or returned empty payload.",
            }

        reader = csv.DictReader(StringIO(text))
        cols = ("latitude", "longitude", "acq_date", "acq_time", "satellite", "confidence", "frp", "daynight")
        total_count = 0
        total_frp = 0.0
        has_frp = False
        records: list[dict[str, Any]] = []

        for row in reader:
            total_count += 1
            frp_raw = row.get("frp")
            if frp_raw not in (None, ""):
                try:
                    total_frp += float(frp_raw)
                    has_frp = True
                except ValueError:
                    pass
            if len(records) < 100:
                records.append({c: row.get(c) for c in cols if c in row})

        if total_count == 0:
            return {
                "available": True,
                "configured": True,
                "source": f"NASA FIRMS ({source})",
                "hotspot_count": 0,
                "total_frp_mw": 0.0,
                "hotspots": [],
                "reason": None,
            }

        return {
            "available": True,
            "configured": True,
            "source": f"NASA FIRMS ({source})",
            "hotspot_count": total_count,
            "total_frp_mw": round(total_frp, 2) if has_frp else None,
            "hotspots": records,
            "reason": None,
        }
    except Exception as exc:
        return {
            "available": False,
            "configured": True,
            "source": f"NASA FIRMS ({source})",
            "hotspot_count": None,
            "total_frp_mw": None,
            "hotspots": [],
            "reason": f"NASA FIRMS request failed: {exc}",
        }


def _build_fire_report(days: int) -> dict[str, Any]:
    eonet = _fetch_nasa_eonet_wildfires()
    firms = _fetch_nasa_firms(days=days)

    return {
        "region": "Delhi NCR & Upwind North India Belt",
        "bbox": FIRE_BBOX,
        "freshness": "real-time" if firms.get("available") else ("latest_available" if eonet.get("available") else "unavailable"),
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "firms": firms,
        "eonet": eonet,
        "summary": {
            "firms_hotspots": firms.get("hotspot_count"),
            "firms_status": "available" if firms.get("available") else "unavailable",
            "eonet_open_wildfires": eonet.get("event_count"),
            "eonet_status": "available" if eonet.get("available") else "unavailable",
        },
    }


def get_fire_status(*, days: int = 1, force_refresh: bool = False) -> dict[str, Any]:
    data, cache_hit = cached_call(
        f"fire:{days}",
        lambda: _build_fire_report(days),
        force_refresh=force_refresh,
    )
    return {**data, "cache_hit": cache_hit}
