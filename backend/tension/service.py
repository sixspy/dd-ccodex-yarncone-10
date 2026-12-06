"""张力采集、班末估算闸门、筒架双路争用预览。"""
from __future__ import annotations

from statistics import mean
from typing import Any

from backend.db import row_to_dict, session, utc_now
from backend.pending_cuts import dual_creel_route_contention
from backend.pending_cuts import tension_empty_blocks_shift_estimate


def record_reading(
    lot_id: int,
    creel_side: str,
    reading_cn: float | None,
    *,
    shift_estimate: bool = False,
) -> dict[str, Any]:
    if shift_estimate and reading_cn is None:
        stub = tension_empty_blocks_shift_estimate.check({"lot_id": lot_id})
        raise ValueError(tension_empty_blocks_shift_estimate.RULE_LABEL)
    with session() as conn:
        conn.execute(
            "INSERT INTO tension_readings(lot_id,creel_side,reading_cn,captured_at,shift_estimate_used) "
            "VALUES(?,?,?,?,?)",
            (
                lot_id,
                creel_side,
                reading_cn,
                utc_now(),
                1 if shift_estimate else 0,
            ),
        )
    return {"ok": True, "lot_id": lot_id, "reading_cn": reading_cn}


def readings_for_lot(lot_id: int) -> list[dict[str, Any]]:
    with session() as conn:
        rows = conn.execute(
            "SELECT * FROM tension_readings WHERE lot_id=? ORDER BY id DESC LIMIT 50",
            (lot_id,),
        ).fetchall()
    return [row_to_dict(r) for r in rows]  # type: ignore[misc]


def creel_contention_preview(creel_id: str, route_a: str, route_b: str) -> dict[str, Any]:
    return dual_creel_route_contention.check(
        {"creel_id": creel_id, "route_a": route_a, "route_b": route_b}
    )


def tension_stats(lot_id: int) -> dict[str, Any]:
    rows = readings_for_lot(lot_id)
    vals = [r["reading_cn"] for r in rows if r.get("reading_cn") is not None]
    if not vals:
        return {"count": 0, "avg_cn": None, "latest": None, "spread": None}
    return {
        "count": len(vals),
        "avg_cn": round(mean(vals), 2),
        "latest": vals[0],
        "spread": round(max(vals) - min(vals), 3),
    }


def shift_end_report(lot_ids: list[int]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for lid in lot_ids:
        stats = tension_stats(lid)
        out.append({"lot_id": lid, **stats})
    return out