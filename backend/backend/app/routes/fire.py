from __future__ import annotations

from fastapi import APIRouter, Query

from app.services.fire_service import get_fire_status

router = APIRouter(prefix="/fire", tags=["Fire Detection"])


@router.get("/")
def get_fire(
    days: int = Query(default=1, ge=1, le=10),
    refresh: bool = Query(default=False),
):
    return get_fire_status(days=days, force_refresh=refresh)
