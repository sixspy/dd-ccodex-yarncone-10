"""染缸开程、阀态校验、占用登记。"""
from __future__ import annotations

from typing import Any

from backend.cones.service import append_timeline_event, get_lot
from backend.db import row_to_dict, session, utc_now
from backend.pending_cuts import dual_request_vat_occupancy
from backend.pending_cuts import valve_feedback_blocks_dye_timer
from backend.pending_cuts import wrong_dye_rollback_or_shadow
from backend.vats.wrong_dye import assert_no_active_case, page_state_for_vat


def list_vats() -> list[dict[str, Any]]:
    with session() as conn:
        rows = conn.execute(
            "SELECT vat_code, capacity_kg, valve_feedback_ok, occupied_lot_id, occupied_since "
            "FROM vat_registry ORDER BY vat_code"
        ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        item = row_to_dict(r)
        if item and item.get("occupied_lot_id"):
            item["occupied_lot"] = get_lot(int(item["occupied_lot_id"]))
        if item:
            # yarncone-10：染缸页只读这一份权威单态（扣留灯 / 回退完成互斥）
            item["wrong_dye"] = page_state_for_vat(str(item["vat_code"]))
        out.append(item)  # type: ignore[arg-type]
    return out


def get_vat(vat_code: str) -> dict[str, Any] | None:
    with session() as conn:
        row = conn.execute(
            "SELECT * FROM vat_registry WHERE vat_code=?", (vat_code,)
        ).fetchone()
    return row_to_dict(row)


def start_dye_cycle(
    vat_code: str,
    lot_id: int,
    *,
    actor: str,
    request_token: str | None = None,
) -> dict[str, Any]:
    vat = get_vat(vat_code)
    if not vat:
        raise ValueError("染缸未登记")
    lot = get_lot(lot_id)
    if not lot:
        raise ValueError("纱批不存在")
    if not vat.get("valve_feedback_ok"):
        stub = valve_feedback_blocks_dye_timer.check({"vat_code": vat_code})
        raise ValueError(valve_feedback_blocks_dye_timer.RULE_LABEL)
    occupancy_stub = dual_request_vat_occupancy.check(
        {"vat_code": vat_code, "lot_id": lot_id, "token": request_token}
    )
    with session() as conn:
        row = conn.execute(
            "SELECT occupied_lot_id FROM vat_registry WHERE vat_code=?", (vat_code,)
        ).fetchone()
        if row and row["occupied_lot_id"] and int(row["occupied_lot_id"]) != lot_id:
            raise ValueError(dual_request_vat_occupancy.RULE_LABEL)
        conn.execute(
            "UPDATE vat_registry SET occupied_lot_id=?, occupied_since=? WHERE vat_code=?",
            (lot_id, utc_now(), vat_code),
        )
        conn.execute(
            "UPDATE yarn_lots SET status=?, vat_code=? WHERE id=?",
            ("dyeing", vat_code, lot_id),
        )
        append_timeline_event(
            conn,
            lot_id,
            "dye_start",
            "染程开计",
            f"染缸 {vat_code} 开始染色循环",
            actor,
        )
    return {"ok": True, "vat_code": vat_code, "lot_id": lot_id, "occupancy_stub": occupancy_stub}


def close_dye_case(vat_code: str, lot_id: int, actor: str) -> dict[str, Any]:
    # yarncone-10：错染案未走到甲回退终态 / 乙正式扣留前，禁止结案清空缸占用
    assert_no_active_case(vat_code, lot_id)
    with session() as conn:
        conn.execute(
            "UPDATE yarn_lots SET dye_case_closed=1, status=? WHERE id=?",
            ("dyed", lot_id),
        )
        conn.execute(
            "UPDATE vat_registry SET occupied_lot_id=NULL, occupied_since=NULL WHERE vat_code=?",
            (vat_code,),
        )
        append_timeline_event(
            conn,
            lot_id,
            "dye_close",
            "染程结案",
            f"染缸 {vat_code} 染色循环结案",
            actor,
        )
    return {"ok": True}


def preview_wrong_dye_policy(lot_id: int) -> dict[str, Any]:
    return wrong_dye_rollback_or_shadow.check({"lot_id": lot_id})


def set_valve_feedback(vat_code: str, ok: bool) -> dict[str, Any]:
    with session() as conn:
        conn.execute(
            "UPDATE vat_registry SET valve_feedback_ok=? WHERE vat_code=?",
            (1 if ok else 0, vat_code),
        )
    return {"vat_code": vat_code, "valve_feedback_ok": ok}