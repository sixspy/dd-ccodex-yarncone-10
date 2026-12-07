"""染缸 API。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.auth import require_user
from backend.pending_cuts.wrong_dye_rollback_or_shadow import WrongDyeConflict
from backend.vats import service as vat_svc
from backend.vats import wrong_dye as wd

router = APIRouter(prefix="/api/vats", tags=["vats"])


class StartBody(BaseModel):
    lot_id: int = Field(gt=0)
    request_token: str | None = None


class CloseBody(BaseModel):
    lot_id: int = Field(gt=0)


class ValveBody(BaseModel):
    valve_feedback_ok: bool


class WrongDyeReportBody(BaseModel):
    lot_id: int = Field(gt=0)
    actual_color: str = "青瓷色"
    note: str = ""


class WrongDyeLotBody(BaseModel):
    lot_id: int = Field(gt=0)


class WrongDyeConfirmBody(BaseModel):
    shadow_code: str | None = None
    case_id: int | None = None


@router.get("")
def list_vats_route(_user=Depends(require_user)):
    return {"items": vat_svc.list_vats()}


@router.get("/wrong-dye/cases")
def list_wrong_dye_cases_route(_user=Depends(require_user)):
    return {"items": wd.list_cases(), "board": wd.wrong_dye_board()}


@router.get("/{vat}")
def get_vat_route(vat: str, _user=Depends(require_user)):
    item = vat_svc.get_vat(vat)
    if not item:
        raise HTTPException(status_code=404, detail="染缸不存在")
    item["wrong_dye"] = wd.page_state_for_vat(vat)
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
    try:
        return vat_svc.close_dye_case(vat, body.lot_id, actor)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/{vat}/valve")
def patch_valve(vat: str, body: ValveBody, _user=Depends(require_user)):
    return vat_svc.set_valve_feedback(vat, body.valve_feedback_ok)


@router.get("/{vat}/wrong-dye-preview/{lot_id}")
def wrong_dye_preview(vat: str, lot_id: int, _user=Depends(require_user)):
    return vat_svc.preview_wrong_dye_policy(lot_id)


@router.get("/{vat}/wrong-dye")
def get_wrong_dye_state(vat: str, _user=Depends(require_user)):
    state = wd.page_state_for_vat(vat)
    if state is None:
        raise HTTPException(status_code=404, detail="该染缸暂无错染案底")
    return state


@router.post("/{vat}/wrong-dye/report")
def report_wrong_dye(vat: str, body: WrongDyeReportBody, _user=Depends(require_user)):
    actor = _user.get("display_name", "操作员")
    try:
        return wd.report_wrong_dye(
            vat,
            body.lot_id,
            body.actual_color,
            actor=actor,
            note=body.note,
        )
    except WrongDyeConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{vat}/wrong-dye/rollback")
def rollback_wrong_dye(vat: str, body: WrongDyeLotBody, _user=Depends(require_user)):
    actor = _user.get("display_name", "操作员")
    try:
        return wd.rollback_whole_vat(vat, body.lot_id, actor=actor)
    except WrongDyeConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{vat}/wrong-dye/shadow")
def shadow_wrong_dye(vat: str, body: WrongDyeLotBody, _user=Depends(require_user)):
    actor = _user.get("display_name", "操作员")
    try:
        return wd.create_shadow_detention(vat, body.lot_id, actor=actor)
    except WrongDyeConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{vat}/wrong-dye/confirm")
def confirm_wrong_dye(vat: str, body: WrongDyeConfirmBody, _user=Depends(require_user)):
    actor = _user.get("display_name", "班长")
    try:
        return wd.confirm_shadow_detention(
            shadow_code=body.shadow_code,
            case_id=body.case_id,
            actor=actor,
        )
    except WrongDyeConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
