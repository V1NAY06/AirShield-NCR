from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes.aqi import router as aqi_router
from app.routes.fire import router as fire_router
from app.routes.forecast import router as forecast_router
from app.routes.system import router as system_router
from app.routes.weather import router as weather_router

app = FastAPI(
    title="AirShield NCR API",
    description="Delhi NCR Real-Time Air Quality, Meteorology, Forecast & Fire Intelligence API",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5500",
        "http://localhost:5500",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(aqi_router)
app.include_router(weather_router)
app.include_router(forecast_router)
app.include_router(fire_router)
app.include_router(system_router)


@app.get("/")
def home():
    return {
        "message": "AirShield NCR Backend Running",
        "version": "2.0.0",
        "status": "success",
    }


@app.get("/health")
def health():
    return {"status": "healthy"}
