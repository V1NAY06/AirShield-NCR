import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.routes.aqi import router as aqi_router
from app.routes.fire import router as fire_router
from app.routes.forecast import router as forecast_router
from app.routes.system import router as system_router
from app.routes.weather import router as weather_router

app = FastAPI(
    title="AirShield NCR API",
    description="Delhi NCR Real-Time Air Quality, Meteorology, Forecast & Fire Intelligence API",
    version="2.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://airshield-ncr.vercel.app",
        "https://airshield-ncr06.vercel.app",
    ],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

for _router in (aqi_router, weather_router, forecast_router, fire_router, system_router):
    app.include_router(_router, prefix="/api")


@app.get("/api")
@app.get("/api/")
def api_root():
    return {
        "message": "AirShield NCR Backend Running",
        "version": "2.0.0",
        "status": "success",
    }


@app.get("/api/health")
def health():
    return {"status": "healthy"}


# Local single-origin convenience: when running outside Vercel, serve frontend/ at /
_FRONTEND_DIR = Path(__file__).resolve().parents[3] / "frontend"
if not os.getenv("VERCEL") and _FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIR), html=True), name="frontend")
