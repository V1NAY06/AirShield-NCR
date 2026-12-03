
from fastapi import APIRouter, HTTPException
from app.services.weather_service import WeatherServiceError, get_current_weather

router = APIRouter(prefix="/weather", tags=["Weather"])


@router.get("/")
def get_weather():
    try:
        return get_current_weather()
    except WeatherServiceError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Live weather service unavailable: {exc}",
        ) from exc