from fastapi import APIRouter

router = APIRouter(
    prefix="/aqi",
    tags=["AQI"]
)


@router.get("/")
def get_aqi():
    return {
        "city": "Delhi NCR",
        "aqi": 185,
        "status": "Unhealthy",
        "pm25": 120,
        "pm10": 180
    }