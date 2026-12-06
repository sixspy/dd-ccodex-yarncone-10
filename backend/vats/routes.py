"""染缸 API。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.auth import require_user
from backend.vats import service as vat_svc

router = APIRouter(prefix="/api/vats", tags=["vats"])


class StartBody(BaseModel):
    lot_id: int = Field(gt=0)
    request_token: str | None = None


class CloseBody(BaseModel):
    lot_id: int = Field(gt=0)


class ValveBody(BaseModel):
    valve_feedback_ok: bool


@router.get("")
def list_vats_route(_user=Depends(require_user)):
    return {"items": vat_svc.list_vats()}


@router.get("/{vat}")
def get_vat_route(vat: str, _user=Depends(require_user)):
    item = vat_svc.get_vat(vat)
    if not item:
        raise HTTPException(status_code=404, detail="染缸不存在")
    return item


@router.post("/{vat}/start")
def start_vat(vat: str, body: StartBody, _user=Depends(require_user)):
    actor = _user.get("display_name", "操作员")
    try:
        return vat_svc.start_dye_cycle(
            vat,
            body.lot_id,
            actor=actor,
            request_token=body.request_token,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{vat}/close")
def close_vat(vat: str, body: CloseBody, _user=Depends(require_user)):
    actor = _user.get("display_name", "操作员")
    return vat_svc.close_dye_case(vat, body.lot_id, actor)


@router.patch("/{vat}/valve")
def patch_valve(vat: str, body: ValveBody, _user=Depends(require_user)):
    return vat_svc.set_valve_feedback(vat, body.valve_feedback_ok)


@router.get("/{vat}/wrong-dye-preview/{lot_id}")
def wrong_dye_preview(vat: str, lot_id: int, _user=Depends(require_user)):
    return vat_svc.preview_wrong_dye_policy(lot_id)