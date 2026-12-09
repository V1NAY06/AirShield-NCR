from __future__ import annotations

import csv
from collections import deque
from typing import Any

from app.core.cache import cached_call
from app.core.config import HISTORICAL_CSV_PATH
from app.services.naqi import compute_cpcb_naqi


def _safe_num(raw: Any) -> float | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    try:
        val = float(s)
        if val != val:
            return None
        return val
    except ValueError:
        return None


def _load_historical_summary() -> dict[str, Any]:
    if not HISTORICAL_CSV_PATH.is_file():
        return {
            "available": False,
            "source": "Local Historical CPCB Dataset",
            "freshness": "historical",
            "reason": f"Historical dataset not found at {HISTORICAL_CSV_PATH}",
        }

    numeric_cols = {
        "pm25": "PM2.5 (µg/m³)",
        "pm10": "PM10 (µg/m³)",
        "no2": "NO2 (µg/m³)",
        "so2": "SO2 (µg/m³)",
        "co_mgm3": "CO (mg/m³)",
        "o3": "Ozone (µg/m³)",
    }

    acc: dict[str, dict[str, Any]] = {
        k: {"count": 0, "sum": 0.0, "min": None, "max": None, "latest": None}
        for k in numeric_cols
    }
    record_count = 0
    first_ts: str | None = None
    last_row: dict[str, str] | None = None
    tail_buffer: deque[dict[str, Any]] = deque(maxlen=24)

    with HISTORICAL_CSV_PATH.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            record_count += 1
            ts = str(row.get("Timestamp") or "")
            if first_ts is None:
                first_ts = ts
            last_row = row

            parsed_row: dict[str, Any] = {"timestamp": ts}
            for key, col in numeric_cols.items():
                val = _safe_num(row.get(col))
                parsed_row[key] = round(val, 2) if val is not None else None
                if val is not None:
                    b = acc[key]
                    b["count"] += 1
                    b["sum"] += val
                    b["min"] = val if b["min"] is None or val < b["min"] else b["min"]
                    b["max"] = val if b["max"] is None or val > b["max"] else b["max"]
                    b["latest"] = val
                else:
                    acc[key]["latest"] = None
            tail_buffer.append(parsed_row)

    if record_count == 0 or last_row is None:
        return {
            "available": False,
            "source": "Local Historical CPCB Dataset",
            "freshness": "historical",
            "reason": "Historical dataset is empty.",
        }

    stats: dict[str, Any] = {}
    for key, b in acc.items():
        cnt = b["count"]
        stats[key] = {
            "count": cnt,
            "mean": round(b["sum"] / cnt, 2) if cnt > 0 else None,
            "min": round(b["min"], 2) if b["min"] is not None else None,
            "max": round(b["max"], 2) if b["max"] is not None else None,
            "latest": round(b["latest"], 2) if b["latest"] is not None else None,
        }

    latest_naqi = compute_cpcb_naqi(
        pm25=stats.get("pm25", {}).get("latest"),
        pm10=stats.get("pm10", {}).get("latest"),
        no2=stats.get("no2", {}).get("latest"),
        so2=stats.get("so2", {}).get("latest"),
        co_mg=stats.get("co_mgm3", {}).get("latest"),
        o3=stats.get("o3", {}).get("latest"),
    )

    return {
        "available": True,
        "source": "CPCB Archived Dataset (ITO, Delhi - CPCB)",
        "station_name": str(last_row.get("Station Name") or "ITO, Delhi - CPCB"),
        "city": str(last_row.get("City") or "Delhi"),
        "freshness": "historical",
        "record_count": record_count,
        "date_range": {
            "start": first_ts,
            "end": str(last_row.get("Timestamp") or ""),
        },
        "latest_archived_naqi": latest_naqi,
        "summary_stats": stats,
        "recent_archived_rows": list(tail_buffer),
    }


def get_historical_cpcb_summary(*, force_refresh: bool = False) -> dict[str, Any]:
    data, cache_hit = cached_call(
        "historical:ito_csv",
        _load_historical_summary,
        ttl_seconds=3600,
        force_refresh=force_refresh,
    )
    return {**data, "cache_hit": cache_hit}
