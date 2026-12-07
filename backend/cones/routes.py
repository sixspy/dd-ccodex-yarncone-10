"""纱批 HTTP 路由。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.auth import require_user
from backend.cones import service as cone_svc
from backend.vats.wrong_dye import case_for_lot

router = APIRouter(prefix="/api/cones", tags=["cones"])


class MetersBody(BaseModel):
    upper_meters: float = Field(gt=0)
    lower_meters: float = Field(gt=0)
    bobbin_aligned: bool = True


class TwistBody(BaseModel):
    twist_cpm: float = Field(gt=0)


class VatHangBody(BaseModel):
    vat_code: str = Field(min_length=2, max_length=16)


class DualStampBody(BaseModel):
    dye_stamp_ok: bool
    cone_stamp_ok: bool


@router.get("")
def list_cones(
    request: Request,
    status: str | None = None,
    search: str | None = None,
    _user=Depends(require_user),
):
    return {"items": cone_svc.list_lots(status=status, search=search)}


@router.get("/summary/status")
def status_summary(_user=Depends(require_user)):
    return {"cards": cone_svc.lot_summary_cards()}


@router.get("/{lot_id}")
def get_cone(lot_id: int, _user=Depends(require_user)):
    lot = cone_svc.get_lot(lot_id)
    if not lot:
        raise HTTPException(status_code=404, detail="纱批不存在")
    gate = cone_svc.preview_winding_gate(lot_id)
    return {"lot": lot, "winding_gate": gate, "wrong_dye": case_for_lot(lot_id)}


@router.get("/{lot_id}/timeline")
def cone_timeline(lot_id: int, _user=Depends(require_user)):
    if not cone_svc.get_lot(lot_id):
        raise HTTPException(status_code=404, detail="纱批不存在")
    return {"lot_id": lot_id, "events": cone_svc.timeline_for_lot(lot_id)}


@router.post("/{lot_id}/meters")
def post_meters(lot_id: int, body: MetersBody, request: Request, _user=Depends(require_user)):
    user = require_user(request)
    try:
        return cone_svc.record_winding_meters(
            lot_id,
            upper_meters=body.upper_meters,
            lower_meters=body.lower_meters,
            bobbin_aligned=body.bobbin_aligned,
            actor=user["display_name"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/{lot_id}/twist")
def patch_twist(lot_id: int, body: TwistBody, request: Request, _user=Depends(require_user)):
    user = require_user(request)
    try:
        return cone_svc.update_twist_point(lot_id, body.twist_cpm, user["display_name"])
    except NotImplementedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{lot_id}/vat-hang")
def post_vat_hang(lot_id: int, body: VatHangBody, request: Request, _user=Depends(require_user)):
    user = require_user(request)
    try:
        return cone_svc.attach_vat(lot_id, body.vat_code, user["display_name"])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{lot_id}/dual-stamp")
def post_dual_stamp(lot_id: int, body: DualStampBody, request: Request, _user=Depends(require_user)):
    user = require_user(request)
    try:
        return cone_svc.mark_finished_dual_stamp(
            lot_id, body.dye_stamp_ok, body.cone_stamp_ok, user["display_name"]
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc