"""出库签 API。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.auth import require_user
from backend.outbound import service as outbound_svc

router = APIRouter(prefix="/api/outbound", tags=["outbound"])


class SignBody(BaseModel):
    lot_id: int = Field(gt=0)
    twist_value: float | None = None
    prefill_twist: bool = False


class PrintTwistBody(BaseModel):
    slip_code: str
    twist_value: float = Field(gt=0)


@router.get("/slips")
def get_slips(_user=Depends(require_user)):
    return {"items": outbound_svc.list_slips()}


@router.post("/sign")
def post_sign(body: SignBody, _user=Depends(require_user)):
    actor = _user.get("display_name", "操作员")
    try:
        return outbound_svc.sign_outbound(
            body.lot_id,
            actor=actor,
            twist_value=body.twist_value,
            prefill_twist=body.prefill_twist,
        )
    except NotImplementedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/print-twist")
def post_print_twist(body: PrintTwistBody, _user=Depends(require_user)):
    try:
        return outbound_svc.print_twist_on_slip(body.slip_code, body.twist_value)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc