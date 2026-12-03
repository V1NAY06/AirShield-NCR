from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

import pandas as pd
import requests
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

# ============================================================
# CONFIGURATION
# ============================================================

load_dotenv()

APP_NAME = "AirShield NCR API"
APP_VERSION = "1.0.0"

# Delhi coordinates
DELHI_LAT = 28.6139
DELHI_LON = 77.2090

# NCR bounding box
NCR_BBOX = {
    "west": 76.70,
    "south": 27.90,
    "east": 77.80,
    "north": 29.30,
}

# NASA FIRMS
FIRMS_MAP_KEY = os.getenv("FIRMS_MAP_KEY", "").strip()

# Current FIRMS API source.
# VIIRS NOAA-20 NRT is used because FIRMS currently provides
# NOAA-20 and NOAA-21 products.
FIRMS_SOURCE = os.getenv(
    "FIRMS_SOURCE",
    "VIIRS_NOAA20_NRT"
)

REQUEST_TIMEOUT = 20


# ============================================================
# FASTAPI APP
# ============================================================

app = FastAPI(
    title=APP_NAME,
    description=(
        "AirShield NCR backend for Delhi NCR air-quality "
        "intelligence, weather, fire hotspot monitoring "
        "and future forecast services."
    ),
    version=APP_VERSION,
)


# ============================================================
# CORS
# ============================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def safe_float(value: Any) -> float | None:
    """
    Safely convert a value to float.
    """
    try:
        if value is None:
            return None

        return float(value)

    except (TypeError, ValueError):
        return None


def get_json(
    url: str,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    GET a JSON API and return the parsed response.
    """
    try:

        response = requests.get(
            url,
            params=params,
            timeout=REQUEST_TIMEOUT,
        )

        response.raise_for_status()

        return response.json()

    except requests.RequestException as exc:

        raise HTTPException(
            status_code=502,
            detail=f"External API request failed: {exc}",
        ) from exc

    except ValueError as exc:

        raise HTTPException(
            status_code=502,
            detail="External API returned invalid JSON.",
        ) from exc


# ============================================================
# ROOT
# ============================================================

@app.get("/")
def root():
    return {
        "service": APP_NAME,
        "version": APP_VERSION,
        "status": "online",
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
    }


# ============================================================
# HEALTH
# ============================================================

@app.get("/api/health")
def health():

    return {
        "status": "healthy",
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
        "services": {
            "api": "online",
            "weather": "connected",
            "fire_hotspots": (
                "configured"
                if FIRMS_MAP_KEY
                else "map_key_required"
            ),
            "air_quality": "not_connected_yet",
            "database": "not_connected_yet",
            "forecast_engine": "not_connected_yet",
            "ml_engine": "not_connected_yet",
        },
    }


# ============================================================
# WEATHER
# ============================================================

@app.get("/api/weather")
def get_weather():

    """
    Get current Delhi weather from Open-Meteo.
    """

    url = "https://api.open-meteo.com/v1/forecast"

    params = {
        "latitude": DELHI_LAT,
        "longitude": DELHI_LON,

        "current": ",".join([
            "temperature_2m",
            "relative_humidity_2m",
            "apparent_temperature",
            "pressure_msl",
            "wind_speed_10m",
            "wind_direction_10m",
            "precipitation",
            "weather_code",
        ]),

        "timezone": "Asia/Kolkata",
    }

    data = get_json(
        url,
        params,
    )

    current = data.get(
        "current",
        {}
    )

    return {
        "source": "Open-Meteo",
        "location": {
            "name": "Delhi",
            "latitude": DELHI_LAT,
            "longitude": DELHI_LON,
        },
        "timestamp": current.get(
            "time"
        ),
        "temperature_c": safe_float(
            current.get("temperature_2m")
        ),
        "humidity_percent": safe_float(
            current.get("relative_humidity_2m")
        ),
        "apparent_temperature_c": safe_float(
            current.get("apparent_temperature")
        ),
        "pressure_hpa": safe_float(
            current.get("pressure_msl")
        ),
        "wind_speed_kmh": safe_float(
            current.get("wind_speed_10m")
        ),
        "wind_direction_deg": safe_float(
            current.get("wind_direction_10m")
        ),
        "precipitation_mm": safe_float(
            current.get("precipitation")
        ),
        "weather_code": current.get(
            "weather_code"
        ),
    }


# ============================================================
# 72-HOUR WEATHER
# ============================================================

@app.get("/api/weather/forecast")
def get_weather_forecast():

    """
    Get 72-hour weather forecast for Delhi.
    """

    url = "https://api.open-meteo.com/v1/forecast"

    params = {
        "latitude": DELHI_LAT,
        "longitude": DELHI_LON,

        "hourly": ",".join([
            "temperature_2m",
            "relative_humidity_2m",
            "surface_pressure",
            "wind_speed_10m",
            "wind_direction_10m",
            "precipitation_probability",
            "precipitation",
        ]),

        "forecast_hours": 72,

        "timezone": "Asia/Kolkata",
    }

    data = get_json(
        url,
        params,
    )

    hourly = data.get(
        "hourly",
        {}
    )

    times = hourly.get(
        "time",
        []
    )

    temperature = hourly.get(
        "temperature_2m",
        []
    )

    humidity = hourly.get(
        "relative_humidity_2m",
        []
    )

    pressure = hourly.get(
        "surface_pressure",
        []
    )

    wind_speed = hourly.get(
        "wind_speed_10m",
        []
    )

    wind_direction = hourly.get(
        "wind_direction_10m",
        []
    )

    precipitation_probability = hourly.get(
        "precipitation_probability",
        []
    )

    forecast = []

    for index, timestamp in enumerate(times):

        forecast.append(
            {
                "time": timestamp,

                "temperature_c": (
                    temperature[index]
                    if index < len(temperature)
                    else None
                ),

                "humidity_percent": (
                    humidity[index]
                    if index < len(humidity)
                    else None
                ),

                "pressure_hpa": (
                    pressure[index]
                    if index < len(pressure)
                    else None
                ),

                "wind_speed_kmh": (
                    wind_speed[index]
                    if index < len(wind_speed)
                    else None
                ),

                "wind_direction_deg": (
                    wind_direction[index]
                    if index < len(wind_direction)
                    else None
                ),

                "precipitation_probability": (
                    precipitation_probability[index]
                    if index < len(
                        precipitation_probability
                    )
                    else None
                ),
            }
        )

    return {
        "source": "Open-Meteo",
        "location": "Delhi NCR",
        "forecast_hours": 72,
        "data": forecast,
    }


# ============================================================
# NASA FIRMS FIRE HOTSPOTS
# ============================================================

@app.get("/api/fire-hotspots")
def get_fire_hotspots(
    days: int = Query(
        default=1,
        ge=1,
        le=10,
    )
):

    """
    Fetch NASA FIRMS fire hotspot data around Delhi NCR.

    Requires:
        FIRMS_MAP_KEY

    Environment variable:
        FIRMS_MAP_KEY=your_key_here
    """

    if not FIRMS_MAP_KEY:

        raise HTTPException(
            status_code=503,
            detail=(
                "NASA FIRMS MAP_KEY is not configured. "
                "Add FIRMS_MAP_KEY to backend/.env."
            ),
        )


    # FIRMS area API uses:
    #
    # west,south,east,north
    #
    area = (
        f"{NCR_BBOX['west']},"
        f"{NCR_BBOX['south']},"
        f"{NCR_BBOX['east']},"
        f"{NCR_BBOX['north']}"
    )


    url = (
        "https://firms.modaps.eosdis.nasa.gov/"
        f"api/area/csv/"
        f"{FIRMS_MAP_KEY}/"
        f"{FIRMS_SOURCE}/"
        f"{area}/"
        f"{days}"
    )


    try:

        response = requests.get(
            url,
            timeout=REQUEST_TIMEOUT,
        )

        response.raise_for_status()

    except requests.RequestException as exc:

        raise HTTPException(
            status_code=502,
            detail=(
                f"NASA FIRMS request failed: {exc}"
            ),
        ) from exc


    try:

        from io import StringIO

        df = pd.read_csv(
            StringIO(
                response.text
            )
        )

    except Exception as exc:

        raise HTTPException(
            status_code=502,
            detail=(
                "Unable to parse NASA FIRMS "
                "response."
            ),
        ) from exc


    if df.empty:

        return {
            "source": "NASA FIRMS",
            "region": "Delhi NCR",
            "hotspot_count": 0,
            "data": [],
        }


    # Keep useful fields only.

    preferred_columns = [
        "latitude",
        "longitude",
        "acq_date",
        "acq_time",
        "satellite",
        "instrument",
        "confidence",
        "frp",
        "daynight",
    ]


    available_columns = [
        column
        for column in preferred_columns
        if column in df.columns
    ]


    records = (
        df[available_columns]
        .where(pd.notnull(df), None)
        .to_dict(
            orient="records"
        )
    )


    return {
        "source": "NASA FIRMS",
        "region": "Delhi NCR",
        "sensor": FIRMS_SOURCE,
        "hotspot_count": len(records),
        "data": records,
    }


# ============================================================
# FIRE HOTSPOT SUMMARY
# ============================================================

@app.get("/api/fire-hotspots/summary")
def get_fire_hotspot_summary():

    """
    Lightweight summary endpoint.
    """

    if not FIRMS_MAP_KEY:

        return {
            "source": "NASA FIRMS",
            "configured": False,
            "hotspot_count": None,
            "message": (
                "Configure FIRMS_MAP_KEY "
                "to activate hotspot data."
            ),
        }


    data = get_fire_hotspots(
        days=1
    )

    records = data.get(
        "data",
        []
    )


    total_frp = 0.0


    for record in records:

        value = safe_float(
            record.get("frp")
        )

        if value is not None:

            total_frp += value


    return {
        "source": "NASA FIRMS",
        "configured": True,
        "region": "Delhi NCR",
        "hotspot_count": len(records),
        "total_frp": round(
            total_frp,
            2
        ),
    }


# ============================================================
# AIR QUALITY
# ============================================================

@app.get("/api/air-quality")
def get_air_quality():

    """
    Air-quality endpoint placeholder.

    We intentionally do not invent CPCB observations here.
    This endpoint will be connected to the selected official
    observation source after API credentials/access are configured.
    """

    return {
        "source": None,
        "configured": False,
        "region": "Delhi NCR",
        "message": (
            "Air-quality observation source is not "
            "connected yet. Configure the official data "
            "source before production use."
        ),
        "data": [],
    }


# ============================================================
# POLLUTANTS
# ============================================================

@app.get("/api/pollutants")
def get_pollutants():

    air_quality = get_air_quality()

    return {
        "region": "Delhi NCR",
        "source": air_quality.get(
            "source"
        ),
        "configured": air_quality.get(
            "configured"
        ),
        "pollutants": air_quality.get(
            "data",
            []
        ),
    }


# ============================================================
# AQI
# ============================================================

@app.get("/api/aqi")
def get_aqi():

    """
    AQI endpoint.

    AQI should be calculated from actual observed pollutant
    concentrations using the applicable official methodology.
    Until that source is connected, no fabricated AQI is returned.
    """

    return {
        "region": "Delhi NCR",
        "configured": False,
        "aqi": None,
        "category": None,
        "message": (
            "AQI calculation is waiting for connected "
            "official pollutant observations."
        ),
    }


# ============================================================
# SOURCE ATTRIBUTION
# ============================================================

@app.get("/api/source-attribution")
def get_source_attribution():

    """
    Source attribution is a model-derived product.

    It should be populated after the atmospheric chemistry /
    source-apportionment model is connected.
    """

    return {
        "region": "Delhi NCR",
        "configured": False,
        "message": (
            "Source attribution model is not connected yet."
        ),
        "sources": [],
    }


# ============================================================
# INVERSION / PBL
# ============================================================

@app.get("/api/inversion-pbl")
def get_inversion_pbl():

    """
    Atmospheric boundary-layer endpoint.

    A proper PBL/inversion estimate requires vertical
    atmospheric/model data. We do not fabricate it.
    """

    return {
        "region": "Delhi NCR",
        "configured": False,
        "inversion": {
            "severity": None,
            "height_m": None,
            "duration_hours": None,
        },
        "pbl": {
            "height_m": None,
        },
        "message": (
            "Vertical atmospheric model data is not "
            "connected yet."
        ),
    }


# ============================================================
# FORECAST
# ============================================================

@app.get("/api/forecast")
def get_forecast():

    """
    Forecast endpoint.

    The final 72-hour AQI forecast will come from the
    AirShield forecasting / ML engine.

    For now, return the actual weather forecast so that
    the frontend can already consume real forecast input.
    """

    weather = get_weather_forecast()

    return {
        "region": "Delhi NCR",
        "horizon_hours": 72,
        "forecast_engine": {
            "status": "not_connected",
            "message": (
                "AQI forecast model will be connected "
                "after historical pollution data collection."
            ),
        },
        "weather_inputs": weather,
    }


# ============================================================
# ALERTS
# ============================================================

@app.get("/api/alerts")
def get_alerts():

    """
    Alerts will eventually be generated from forecast,
    source attribution and atmospheric thresholds.
    """

    return {
        "region": "Delhi NCR",
        "configured": False,
        "alerts": [],
        "message": (
            "Alert engine will activate after forecast "
            "and air-quality observation pipelines are connected."
        ),
    }


# ============================================================
# VALIDATION
# ============================================================

@app.get("/api/validation")
def get_validation():

    """
    Model validation requires historical observations and
    corresponding model forecasts.
    """

    return {
        "configured": False,
        "metrics": {},
        "message": (
            "Validation will become available after the "
            "historical training/forecast dataset is collected."
        ),
    }


# ============================================================
# SYSTEM HEALTH
# ============================================================

@app.get("/api/system-health")
def get_system_health():

    firms_status = (
        "online"
        if FIRMS_MAP_KEY
        else "configuration_required"
    )

    return {
        "api": "online",
        "weather": "online",
        "nasa_firms": firms_status,
        "air_quality": "pending",
        "database": "pending",
        "forecast_engine": "pending",
        "ml_engine": "pending",
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
    }


# ============================================================
# RUN DIRECTLY
# ============================================================


@app.get("/api/air-quality-live")
def air_quality_live():

    df = pd.read_csv("delhi_air_quality.csv")

    pm25_column = None

    for column in df.columns:

        name = str(column).lower()

        if "pm2.5" in name or "pm25" in name:
            pm25_column = column
            break

    if pm25_column is None:

        return {
            "error": "PM2.5 column not found",
            "columns": list(df.columns)
        }

    df[pm25_column] = pd.to_numeric(
        df[pm25_column],
        errors="coerce"
    )

    df = df.dropna(
        subset=[pm25_column]
    )

    latest = df.iloc[-1]

    return {
        "pm25": float(
            latest[pm25_column]
        )
    }


if __name__ == "__main__":

    import uvicorn

    uvicorn.run(
        "main:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
    )