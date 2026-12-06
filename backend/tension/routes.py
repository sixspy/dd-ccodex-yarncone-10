"""张力仪 HTTP。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.auth import require_user
from backend.tension import service as tension_svc

router = APIRouter(prefix="/api/tension", tags=["tension"])


class ReadingBody(BaseModel):
    lot_id: int
    creel_side: str = Field(pattern="^(left|right)$")
    reading_cn: float | None = None
    shift_estimate: bool = False


class CreelBody(BaseModel):
    creel_id: str
    route_a: str
    route_b: str


@router.get("/lots/{lot_id}")
def lot_readings(lot_id: int, _user=Depends(require_user)):
    return {
        "readings": tension_svc.readings_for_lot(lot_id),
        "stats": tension_svc.tension_stats(lot_id),
    }


@router.post("/readings")
def post_reading(body: ReadingBody, _user=Depends(require_user)):
    try:
        return tension_svc.record_reading(
            body.lot_id,
            body.creel_side,
            body.reading_cn,
            shift_estimate=body.shift_estimate,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/creel-contention/preview")
def creel_preview(body: CreelBody, _user=Depends(require_user)):
    return tension_svc.creel_contention_preview(body.creel_id, body.route_a, body.route_b)