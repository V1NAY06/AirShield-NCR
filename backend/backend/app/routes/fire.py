from fastapi import APIRouter

router = APIRouter(prefix="/fire", tags=["Fire Detection"])


@router.get("/")
def get_fire_status():
    return {
        "city": "Delhi NCR",
        "fire_detected": False,
        "risk_level": "Low",
        "message": "No fire detected"
    }