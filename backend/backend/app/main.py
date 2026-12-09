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
        "https://airshield-ncr06.vercel.app",
    ],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

for _router in (aqi_router, weather_router, forecast_router, fire_router, system_router):
    # Direct paths for local backend (http://127.0.0.1:8000/aqi/...)
    app.include_router(_router)
    # /api-prefixed paths for Vercel rewrites (https://<domain>/api/aqi/...)
    app.include_router(_router, prefix="/api", include_in_schema=False)


@app.get("/")
@app.get("/api")
@app.get("/api/")
def home():
    return {
        "message": "AirShield NCR Backend Running",
        "version": "2.0.0",
        "status": "success",
    }


@app.get("/health")
@app.get("/api/health")
def health():
    return {"status": "healthy"}
