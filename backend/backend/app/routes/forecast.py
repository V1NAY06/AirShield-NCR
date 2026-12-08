from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.schemas import AQIInput
from app.services.forecast_service import ForecastServiceError, get_72h_forecast
from app.services.naqi import compute_cpcb_naqi

router = APIRouter(prefix="/forecast", tags=["Forecast"])


@router.get("/")
def get_forecast(
    city: str = Query(default="delhi", description="NCR city: delhi, noida, gurugram, ghaziabad, faridabad"),
    refresh: bool = Query(default=False),
):
    try:
        return get_72h_forecast(city, force_refresh=refresh)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ForecastServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/predict")
def predict_forecast(data: AQIInput):
    """
    Deterministic CPCB NAQI sub-index computation from supplied pollutant concentrations.
    (Replaces the previous toy 8-row nearest-neighbor stub.)
    """
    naqi = compute_cpcb_naqi(pm25=data.pm25, pm10=data.pm10)
    return {
        "method": "Official CPCB NAQI breakpoint formula",
        "pm25": data.pm25,
        "pm10": data.pm10,
        "temperature": data.temperature,
        "humidity": data.humidity,
        "computed_aqi": naqi["aqi"],
        "status": naqi["category"],
        "prominent_pollutant": naqi["prominent_pollutant"],
        "sub_indices": naqi["sub_indices"],
    }
