from __future__ import annotations

from typing import Any

import pandas as pd

from app.core.cache import cached_call
from app.core.config import HISTORICAL_CSV_PATH
from app.services.naqi import compute_cpcb_naqi


def _load_historical_summary() -> dict[str, Any]:
    if not HISTORICAL_CSV_PATH.is_file():
        return {
            "available": False,
            "source": "Local Historical CPCB Dataset",
            "freshness": "historical",
            "reason": f"Historical dataset not found at {HISTORICAL_CSV_PATH}",
        }

    df = pd.read_csv(HISTORICAL_CSV_PATH)
    if df.empty:
        return {
            "available": False,
            "source": "Local Historical CPCB Dataset",
            "freshness": "historical",
            "reason": "Historical dataset is empty.",
        }

    numeric_cols = {
        "pm25": "PM2.5 (µg/m³)",
        "pm10": "PM10 (µg/m³)",
        "no2": "NO2 (µg/m³)",
        "so2": "SO2 (µg/m³)",
        "co_mgm3": "CO (mg/m³)",
        "o3": "Ozone (µg/m³)",
    }

    for col in numeric_cols.values():
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    latest_row = df.iloc[-1]
    stats: dict[str, Any] = {}
    for key, col in numeric_cols.items():
        if col in df.columns:
            series = df[col].dropna()
            stats[key] = {
                "count": int(series.shape[0]),
                "mean": round(float(series.mean()), 2) if not series.empty else None,
                "min": round(float(series.min()), 2) if not series.empty else None,
                "max": round(float(series.max()), 2) if not series.empty else None,
                "latest": round(float(latest_row[col]), 2)
                if pd.notnull(latest_row[col])
                else None,
            }

    latest_naqi = compute_cpcb_naqi(
        pm25=stats.get("pm25", {}).get("latest"),
        pm10=stats.get("pm10", {}).get("latest"),
        no2=stats.get("no2", {}).get("latest"),
        so2=stats.get("so2", {}).get("latest"),
        co_mg=stats.get("co_mgm3", {}).get("latest"),
        o3=stats.get("o3", {}).get("latest"),
    )

    # Return last 24 rows (15-min intervals = 6 hours) for inspection
    tail_rows = []
    for _, row in df.tail(24).iterrows():
        tail_rows.append(
            {
                "timestamp": str(row.get("Timestamp")),
                "pm25": round(float(row["PM2.5 (µg/m³)"]), 2)
                if pd.notnull(row.get("PM2.5 (µg/m³)"))
                else None,
                "pm10": round(float(row["PM10 (µg/m³)"]), 2)
                if pd.notnull(row.get("PM10 (µg/m³)"))
                else None,
                "no2": round(float(row["NO2 (µg/m³)"]), 2)
                if pd.notnull(row.get("NO2 (µg/m³)"))
                else None,
                "so2": round(float(row["SO2 (µg/m³)"]), 2)
                if pd.notnull(row.get("SO2 (µg/m³)"))
                else None,
                "co_mgm3": round(float(row["CO (mg/m³)"]), 2)
                if pd.notnull(row.get("CO (mg/m³)"))
                else None,
                "o3": round(float(row["Ozone (µg/m³)"]), 2)
                if pd.notnull(row.get("Ozone (µg/m³)"))
                else None,
            }
        )

    return {
        "available": True,
        "source": "CPCB Archived Dataset (ITO, Delhi - CPCB)",
        "station_name": str(latest_row.get("Station Name") or "ITO, Delhi - CPCB"),
        "city": str(latest_row.get("City") or "Delhi"),
        "freshness": "historical",
        "record_count": int(df.shape[0]),
        "date_range": {
            "start": str(df["Timestamp"].iloc[0]),
            "end": str(df["Timestamp"].iloc[-1]),
        },
        "latest_archived_naqi": latest_naqi,
        "summary_stats": stats,
        "recent_archived_rows": tail_rows,
    }


def get_historical_cpcb_summary(*, force_refresh: bool = False) -> dict[str, Any]:
    data, cache_hit = cached_call(
        "historical:ito_csv",
        _load_historical_summary,
        ttl_seconds=3600,
        force_refresh=force_refresh,
    )
    return {**data, "cache_hit": cache_hit}
