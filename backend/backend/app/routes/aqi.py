from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.services.aqi_service import get_city_air_quality, get_ncr_air_quality
from app.services.historical_service import get_historical_cpcb_summary

router = APIRouter(prefix="/aqi", tags=["AQI"])


@router.get("/")
def get_aqi(
    city: str = Query(default="delhi", description="NCR city: delhi, noida, gurugram, ghaziabad, faridabad"),
    refresh: bool = Query(default=False, description="Bypass cache and fetch fresh upstream data"),
):
    try:
        return get_city_air_quality(city, force_refresh=refresh)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/ncr")
def get_all_ncr_aqi(
    refresh: bool = Query(default=False, description="Bypass cache and fetch fresh upstream data"),
):
    return get_ncr_air_quality(force_refresh=refresh)


@router.get("/historical")
def get_historical_aqi(
    refresh: bool = Query(default=False, description="Reload historical CPCB CSV summary"),
):
    return get_historical_cpcb_summary(force_refresh=refresh)
