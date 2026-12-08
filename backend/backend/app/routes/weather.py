from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.services.weather_service import (
    WeatherServiceError,
    get_current_weather,
    get_inversion_pbl,
)

router = APIRouter(prefix="/weather", tags=["Weather"])


@router.get("/")
def get_weather(
    city: str = Query(default="delhi", description="NCR city: delhi, noida, gurugram, ghaziabad, faridabad"),
    refresh: bool = Query(default=False, description="Bypass cache and fetch fresh weather"),
):
    try:
        return get_current_weather(city, force_refresh=refresh)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except WeatherServiceError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Live weather service unavailable: {exc}",
        ) from exc


@router.get("/inversion-pbl")
def get_pbl(
    city: str = Query(default="delhi"),
    refresh: bool = Query(default=False),
):
    try:
        return get_inversion_pbl(city, force_refresh=refresh)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except WeatherServiceError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Live atmospheric boundary layer service unavailable: {exc}",
        ) from exc
