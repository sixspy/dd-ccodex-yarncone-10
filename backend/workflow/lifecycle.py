"""络筒染色全流程状态推演与班次摘要（只读聚合）。"""
from __future__ import annotations

from typing import Any

from backend.cones.service import get_lot, list_lots, timeline_for_lot
from backend.domain.dye_metrology import (
    build_hotspot_blurb,
    format_meters_pair,
    health_color_token,
    lot_risk_weight,
    outbound_readiness_score,
    twist_grade,
    upper_lower_skew_pct,
)
from backend.tension.service import tension_stats
from backend.vats.service import get_vat


STAGE_ORDER = [
    "queued",
    "dyeing",
    "dyed",
    "wound",
    "finished",
    "shipped",
]


def stage_index(status: str) -> int:
    try:
        return STAGE_ORDER.index(status)
    except ValueError:
        return -1


def can_advance(current: str, target: str) -> bool:
    ci = stage_index(current)
    ti = stage_index(target)
    if ci < 0 or ti < 0:
        return False
    return ti == ci + 1


def lot_health_snapshot(lot_id: int) -> dict[str, Any]:
    lot = get_lot(lot_id)
    if not lot:
        return {"ok": False}
    timeline = timeline_for_lot(lot_id)
    tension = tension_stats(lot_id)
    vat = get_vat(lot["vat_code"]) if lot.get("vat_code") else None
    blockers: list[str] = []
    if lot["moisture_pct"] > 7.5:
        blockers.append("含水偏高")
    if lot.get("colorfast_pending"):
        blockers.append("色牢样未回")
    if not lot.get("dye_case_closed") and lot.get("status") in {"dyed", "wound", "finished"}:
        blockers.append("染程未结案")
    skew = upper_lower_skew_pct(lot.get("upper_meters"), lot.get("lower_meters"))
    risk = lot_risk_weight(
        float(lot["moisture_pct"]),
        bool(lot.get("colorfast_pending")),
        bool(lot.get("dye_case_closed")),
        tension.get("spread") if isinstance(tension, dict) else None,
    )
    ready = outbound_readiness_score(
        dye_closed=bool(lot.get("dye_case_closed")),
        colorfast_pending=bool(lot.get("colorfast_pending")),
        moisture_pct=float(lot["moisture_pct"]),
        sale_grade=str(lot.get("sale_grade", "mass")),
    )
    return {
        "lot": lot,
        "timeline_count": len(timeline),
        "last_event": timeline[-1] if timeline else None,
        "tension": tension,
        "vat": vat,
        "blockers": blockers,
        "meters_label": format_meters_pair(lot.get("upper_meters"), lot.get("lower_meters")),
        "twist_grade": twist_grade(float(lot["target_twist_cpm"])),
        "meter_skew_pct": skew,
        "risk_weight": risk,
        "outbound_score": ready,
        "health_token": health_color_token(ready),
        "blurb": build_hotspot_blurb(
            lot["lot_code"], lot["color_name"], blockers, risk
        ),
    }


def bench_digest() -> dict[str, Any]:
    lots = list_lots(limit=500)
    by_status: dict[str, int] = {}
    for lot in lots:
        st = lot["status"]
        by_status[st] = by_status.get(st, 0) + 1
    moist_high = sum(1 for lot in lots if lot["moisture_pct"] > 7.5)
    colorfast_wait = sum(1 for lot in lots if lot.get("colorfast_pending"))
    return {
        "total": len(lots),
        "by_status": by_status,
        "moist_high": moist_high,
        "colorfast_wait": colorfast_wait,
    }


def describe_transition(from_status: str, to_status: str) -> str:
    labels = {
        "queued": "待排缸",
        "dyeing": "染色中",
        "dyed": "染毕待络",
        "wound": "已络筒",
        "finished": "成品库",
        "shipped": "已出库",
    }
    a = labels.get(from_status, from_status)
    b = labels.get(to_status, to_status)
    return f"由「{a}」推进至「{b}」"