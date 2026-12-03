from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="AirShield NCR API",
    description="Delhi NCR Coupled AQI Forecasting System",
    version="1.0.0"
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5500",
        "http://localhost:5500"
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def home():
    return {"message": "AirShield NCR API is running"}


@app.get("/aqi/")
def get_aqi():
    return {
        "city": "Delhi NCR",
        "aqi": 185,
        "status": "Unhealthy",
        "pm25": 120,
        "pm10": 180
    }


@app.get("/weather/")
def get_weather():
    return {
        "temperature": 32,
        "wind_speed": 12,
        "condition": "Clear"
    }