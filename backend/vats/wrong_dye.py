"""yarncone-10 错染裁决服务：甲（整缸回退）与乙（影子扣留→班长升正）。

择一守恒的实现要点：

1. ``wrong_dye_cases`` 是每个错染缸/批的唯一权威案底，``resolution`` 一旦被
   条件 UPDATE 认领即不可更改；
2. 甲回退把「认领案底 + 写正式回退账 + 清缸占用 + 退回批状态 + 时间线」放在
   同一个 ``BEGIN IMMEDIATE`` 事务里，任何一步失败整体回滚（回退账零增）；
3. 乙影子阶段只写 ``wrong_dye_shadow_book``，不触碰 vat_registry / yarn_lots
   正式栏，也不写时间线；班长确认时再用一个事务原子写正式扣留簿并升正案底；
4. 并发的回退与扣留由 SQLite 写锁串行化，后到者的条件认领 rowcount=0，
   抛 :class:`WrongDyeConflict` —— 恰好一笔成功，账上只留一种结果。
"""
from __future__ import annotations

import secrets
from typing import Any

from backend.cones.service import append_timeline_event, get_lot
from backend.db import row_to_dict, session, utc_now
from backend.pending_cuts.wrong_dye_rollback_or_shadow import (
    ACTIVE_STATUSES,
    MODE_JIA,
    MODE_YI,
    RULE_LABEL,
    SHADOW_PENDING,
    SHADOW_PROMOTED,
    STATUS_DETAINED,
    STATUS_REPORTED,
    STATUS_ROLLED_BACK,
    STATUS_SHADOW,
    WrongDyeConflict,
    WrongDyeFault,
    WrongDyePolicyError,  # noqa: F401  (对外可经 wd.WrongDyePolicyError 取用)
    enforce,
    mode_label,
    status_label,
)

# 测试/故障注入可识别的异常与常量统一从本模块命名空间导出
__all__ = [
    "MODE_JIA",
    "MODE_YI",
    "STATUS_REPORTED",
    "STATUS_SHADOW",
    "STATUS_DETAINED",
    "STATUS_ROLLED_BACK",
    "SHADOW_PENDING",
    "SHADOW_PROMOTED",
    "WrongDyeConflict",
    "WrongDyeFault",
    "WrongDyePolicyError",
    "report_wrong_dye",
    "rollback_whole_vat",
    "create_shadow_detention",
    "confirm_shadow_detention",
    "get_case_for_vat",
    "case_for_lot",
    "page_state_for_vat",
    "list_cases",
    "wrong_dye_board",
    "assert_lot_releasable",
    "assert_no_active_case",
]


def _code(prefix: str, lot_code: str) -> str:
    return f"{prefix}-{lot_code}-{secrets.token_hex(3).upper()}"


def _inject_fault(requested: str | None, checkpoint: str) -> None:
    """失败测钩子：fault_after == checkpoint 时在事务内中断（随后整体回滚）。"""
    if requested == checkpoint:
        raise WrongDyeFault(f"yarncone-10 故障注入：事务在 {checkpoint} 之后中断（模拟写了一半）")


def _get_vat_row(vat_code: str) -> dict[str, Any] | None:
    with session() as conn:
        row = conn.execute(
            "SELECT * FROM vat_registry WHERE vat_code=?", (vat_code,)
        ).fetchone()
    return row_to_dict(row)


def _latest_case_row(
    conn: Any, vat_code: str, lot_id: int
) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM wrong_dye_cases WHERE vat_code=? AND lot_id=? "
        "ORDER BY id DESC LIMIT 1",
        (vat_code, lot_id),
    ).fetchone()
    return row_to_dict(row)


def get_case_for_vat(vat_code: str, lot_id: int | None = None) -> dict[str, Any] | None:
    with session() as conn:
        if lot_id is None:
            row = conn.execute(
                "SELECT * FROM wrong_dye_cases WHERE vat_code=? ORDER BY id DESC LIMIT 1",
                (vat_code,),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM wrong_dye_cases WHERE vat_code=? AND lot_id=? "
                "ORDER BY id DESC LIMIT 1",
                (vat_code, lot_id),
            ).fetchone()
    return row_to_dict(row)


def case_for_lot(lot_id: int) -> dict[str, Any] | None:
    with session() as conn:
        row = conn.execute(
            "SELECT c.*, l.lot_code AS lot_code FROM wrong_dye_cases c "
            "LEFT JOIN yarn_lots l ON l.id = c.lot_id "
            "WHERE c.lot_id=? ORDER BY c.id DESC LIMIT 1",
            (lot_id,),
        ).fetchone()
    return row_to_dict(row)


def list_cases(limit: int = 200) -> list[dict[str, Any]]:
    with session() as conn:
        rows = conn.execute(
            """
            SELECT c.*, l.lot_code AS lot_code, l.color_name AS lot_color,
                   l.status AS lot_status, v.capacity_kg AS vat_capacity
            FROM wrong_dye_cases c
            LEFT JOIN yarn_lots l ON l.id = c.lot_id
            LEFT JOIN vat_registry v ON v.vat_code = c.vat_code
            ORDER BY c.id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [row_to_dict(r) for r in rows]  # type: ignore[misc]


def wrong_dye_board() -> dict[str, Any]:
    cases = list_cases()
    active = [c for c in cases if c.get("status") in ACTIVE_STATUSES]
    return {
        "items": cases,
        "active_count": len(active),
        "reported_count": sum(1 for c in cases if c.get("status") == STATUS_REPORTED),
        "shadow_count": sum(1 for c in cases if c.get("status") == STATUS_SHADOW),
        "detained_count": sum(1 for c in cases if c.get("status") == STATUS_DETAINED),
        "rolled_back_count": sum(1 for c in cases if c.get("status") == STATUS_ROLLED_BACK),
    }


def _state_from_case(case: dict[str, Any]) -> dict[str, Any]:
    cid = int(case["id"])
    with session() as conn:
        rb = conn.execute(
            "SELECT entry_code FROM wrong_dye_rollback_ledger WHERE case_id=?", (cid,)
        ).fetchone()
        sh = conn.execute(
            "SELECT shadow_code, status FROM wrong_dye_shadow_book WHERE case_id=?", (cid,)
        ).fetchone()
        dt = conn.execute(
            "SELECT detention_code FROM wrong_dye_detention_book WHERE case_id=?", (cid,)
        ).fetchone()
        lot_row = conn.execute(
            "SELECT lot_code FROM yarn_lots WHERE id=?", (int(case["lot_id"]),)
        ).fetchone()
    status = str(case["status"])
    resolution = case.get("resolution")
    return {
        "case_id": cid,
        "case_code": case["case_code"],
        "vat_code": case["vat_code"],
        "lot_id": int(case["lot_id"]),
        "lot_code": lot_row["lot_code"] if lot_row else case.get("lot_code"),
        "expected_color": case["expected_color"],
        "actual_color": case["actual_color"],
        "status": status,
        "status_label": status_label(status),
        "resolution": resolution,
        "mode_label": mode_label(resolution),
        # 染缸页唯一灯态：扣留灯（乙通道在影子/正式阶段都亮）与回退完成互斥
        "detention_lamp": status in (STATUS_SHADOW, STATUS_DETAINED),
        "rollback_done": status == STATUS_ROLLED_BACK,
        "rollback_code": rb["entry_code"] if rb else None,
        "shadow_code": sh["shadow_code"] if sh else None,
        "shadow_status": sh["status"] if sh else None,
        "detention_code": dt["detention_code"] if dt else None,
        # 页面动作开关：只有 reported 可二选一；shadow 只能升正
        "can_report": False,
        "can_rollback": status == STATUS_REPORTED,
        "can_shadow": status == STATUS_REPORTED,
        "can_confirm": status == STATUS_SHADOW,
        "message": _state_message(status, resolution, case.get("case_code")),
    }


def _state_message(status: str, resolution: str | None, case_code: str | None) -> str:
    if status == STATUS_REPORTED:
        return f"错染案 {case_code} 已出账，缸仍占用：请裁决整缸回退（甲）或影子扣留（乙）"
    if status == STATUS_SHADOW:
        return f"影子扣留簿已记 {case_code}：正式染程栏零改，待班长确认升正"
    if status == STATUS_DETAINED:
        return f"班长已确认，错染缸正式扣留（{mode_label(resolution)}），禁出库放行"
    if status == STATUS_ROLLED_BACK:
        return f"甲写法整缸回退完成（案号 {case_code}）：回退账与占用、错色撤回同事务完成"
    return RULE_LABEL


def page_state_for_vat(vat_code: str) -> dict[str, Any] | None:
    case = get_case_for_vat(vat_code)
    if not case:
        return None
    return _state_from_case(case)


def _validate_scene(vat_code: str, lot_id: int) -> tuple[dict[str, Any], dict[str, Any]]:
    vat = _get_vat_row(vat_code)
    if not vat:
        raise ValueError("染缸未登记")
    lot = get_lot(lot_id)
    if not lot:
        raise ValueError("纱批不存在")
    occupied = vat.get("occupied_lot_id")
    if occupied is None or int(occupied) != lot_id:
        raise ValueError(
            f"错染复现要求 {vat_code} 仍占用 {lot['lot_code']}，当前缸占用与该批不一致"
        )
    return vat, lot


def report_wrong_dye(
    vat_code: str,
    lot_id: int,
    actual_color: str,
    actor: str,
    note: str = "",
) -> dict[str, Any]:
    """复现/登记错色：错色仍留在缸里（占用不动），同时错色案底出账。"""
    actual_color = (actual_color or "").strip() or "青瓷色"
    _vat, lot = _validate_scene(vat_code, lot_id)
    case_code = _code("WD", lot["lot_code"])
    now = utc_now()
    with session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = _latest_case_row(conn, vat_code, lot_id)
        if existing and existing["status"] in ACTIVE_STATUSES:
            raise WrongDyeConflict(
                f"{RULE_LABEL}：{vat_code} 的 {lot['lot_code']} 已有未裁决错染案 "
                f"{existing['case_code']}（{status_label(existing['status'])}）"
            )
        cur = conn.execute(
            "INSERT INTO wrong_dye_cases(case_code,vat_code,lot_id,expected_color,"
            "actual_color,status,resolution,note,created_by,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                case_code,
                vat_code,
                lot_id,
                lot["color_name"],
                actual_color,
                STATUS_REPORTED,
                None,
                note or "现场发现实际成色与目标色不符",
                actor,
                now,
            ),
        )
        case_id = int(cur.lastrowid)
        append_timeline_event(
            conn,
            lot_id,
            "wrong_dye_report",
            "错染登记出账",
            f"染缸 {vat_code} 实测色「{actual_color}」≠ 目标色「{lot['color_name']}」；"
            f"错色仍在缸内，案号 {case_code}，登记人 {actor}",
            actor,
        )
    case = get_case_for_vat(vat_code, lot_id)
    assert case is not None
    state = _state_from_case(case)
    state["ok"] = True
    state["case_id"] = case_id
    return state


def rollback_whole_vat(
    vat_code: str,
    lot_id: int,
    actor: str,
    *,
    fault_after: str | None = None,
) -> dict[str, Any]:
    """甲写法：整缸回退。占用撤回 + 错色撤回 + 正式回退账写入同一事务。

    ``fault_after`` 仅用于失败测注入：在指定检查点后抛 WrongDyeFault，
    事务整体回滚，保证正式回退账零增、正式占用仍留下。
    """
    lot = get_lot(lot_id)
    if not lot:
        raise ValueError("纱批不存在")
    case = get_case_for_vat(vat_code, lot_id)
    if not case:
        raise ValueError(f"{RULE_LABEL}：尚无错染案底，不能回退")
    # 口径硬闸优先：若乙渠道已选定（此时缸占用可能已维持/变化），直接 409 拒绝混用
    enforce(
        {
            "requested_mode": MODE_JIA,
            "existing_resolution": case.get("resolution"),
            "existing_status": case["status"],
        }
    )
    _vat, _lot = _validate_scene(vat_code, lot_id)

    ledger_code = _code("RB", lot["lot_code"])
    now = utc_now()
    with session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        # 条件认领：只有仍处于 reported 且未选定口径的案底能被甲认领（争用裁决点）
        claim = conn.execute(
            "UPDATE wrong_dye_cases SET status=?, resolution=?, resolved_at=? "
            "WHERE id=? AND resolution IS NULL AND status=?",
            (STATUS_ROLLED_BACK, MODE_JIA, now, int(case["id"]), STATUS_REPORTED),
        )
        if claim.rowcount != 1:
            raise WrongDyeConflict(
                f"{RULE_LABEL}：{vat_code} 的错染案已被另一笔请求裁决，整缸回退未入账"
            )
        _inject_fault(fault_after, "claim")

        conn.execute(
            "INSERT INTO wrong_dye_rollback_ledger(case_id,entry_code,vat_code,lot_id,"
            "withdrawn_occupancy,withdrawn_wrong_color,actor,created_at) "
            "VALUES(?,?,?,?,1,1,?,?)",
            (int(case["id"]), ledger_code, vat_code, lot_id, actor, now),
        )
        _inject_fault(fault_after, "ledger")

        occ = conn.execute(
            "SELECT occupied_lot_id FROM vat_registry WHERE vat_code=?", (vat_code,)
        ).fetchone()
        if occ is None:
            raise ValueError("染缸未登记")
        if occ["occupied_lot_id"] is not None and int(occ["occupied_lot_id"]) != lot_id:
            raise WrongDyeConflict("染缸当前占用与错染案不一致，拒绝整缸回退")
        # 撤回染程占用：缸登记清空
        conn.execute(
            "UPDATE vat_registry SET occupied_lot_id=NULL, occupied_since=NULL WHERE vat_code=?",
            (vat_code,),
        )
        _inject_fault(fault_after, "occupancy")

        # 撤回染程状态：错染批退回待排缸，等待重新排染（目标色名保留作追溯）
        conn.execute("UPDATE yarn_lots SET status='queued' WHERE id=?", (lot_id,))
        _inject_fault(fault_after, "lot")

        append_timeline_event(
            conn,
            lot_id,
            "wrong_dye_rollback",
            "错染整缸回退（甲）",
            f"染缸 {vat_code} 整缸倒回：染程占用与错色同笔撤回；"
            f"正式回退账 {ledger_code}；操作人 {actor}",
            actor,
        )
    return {
        "ok": True,
        "mode": MODE_JIA,
        "mode_label": mode_label(MODE_JIA),
        "case_code": case["case_code"],
        "ledger_code": ledger_code,
        "vat_code": vat_code,
        "lot_id": lot_id,
    }


def create_shadow_detention(
    vat_code: str,
    lot_id: int,
    actor: str,
    note: str = "",
) -> dict[str, Any]:
    """乙写法第一步：只写影子扣留簿；正式染程栏零改。"""
    lot = get_lot(lot_id)
    if not lot:
        raise ValueError("纱批不存在")
    case = get_case_for_vat(vat_code, lot_id)
    if not case:
        raise ValueError(f"{RULE_LABEL}：尚无错染案底，不能影子扣留")
    # 口径硬闸优先：若甲已整缸回退（缸已倒空），仍须以择一冲突 409 拒绝叠记
    enforce(
        {
            "requested_mode": MODE_YI,
            "existing_resolution": case.get("resolution"),
            "existing_status": case["status"],
        }
    )
    _vat, _lot = _validate_scene(vat_code, lot_id)

    shadow_code = _code("SH", lot["lot_code"])
    now = utc_now()
    with session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        claim = conn.execute(
            "UPDATE wrong_dye_cases SET status=?, resolution=? "
            "WHERE id=? AND resolution IS NULL AND status=?",
            (STATUS_SHADOW, MODE_YI, int(case["id"]), STATUS_REPORTED),
        )
        if claim.rowcount != 1:
            raise WrongDyeConflict(
                f"{RULE_LABEL}：{vat_code} 的错染案已被另一笔请求裁决，影子扣留未入账"
            )
        conn.execute(
            "INSERT INTO wrong_dye_shadow_book(shadow_code,case_id,vat_code,lot_id,"
            "actual_color,note,status,created_by,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (
                shadow_code,
                int(case["id"]),
                vat_code,
                lot_id,
                case["actual_color"],
                note or "现场争持：先影子扣留，待班长确认",
                SHADOW_PENDING,
                actor,
                now,
            ),
        )
        # 刻意不写 vat_registry / yarn_lots / dye_timeline —— 升正前正式栏零改
    return {
        "ok": True,
        "mode": MODE_YI,
        "mode_label": mode_label(MODE_YI),
        "case_code": case["case_code"],
        "shadow_code": shadow_code,
        "status": SHADOW_PENDING,
        "vat_code": vat_code,
        "lot_id": lot_id,
    }


def confirm_shadow_detention(
    shadow_code: str | None = None,
    case_id: int | None = None,
    *,
    actor: str = "班长",
    fault_after: str | None = None,
) -> dict[str, Any]:
    """乙写法第二步：班长确认，单事务原子升正为正式扣留态。"""
    if not shadow_code and not case_id:
        raise ValueError("确认升正需要 shadow_code 或 case_id")

    with session() as conn:
        if shadow_code:
            sh_row = conn.execute(
                "SELECT * FROM wrong_dye_shadow_book WHERE shadow_code=?", (shadow_code,)
            ).fetchone()
        else:
            sh_row = conn.execute(
                "SELECT * FROM wrong_dye_shadow_book WHERE case_id=? ORDER BY id DESC LIMIT 1",
                (case_id,),
            ).fetchone()
    if not sh_row:
        raise ValueError("影子扣留记录不存在")
    shadow = row_to_dict(sh_row)
    assert shadow is not None
    if shadow["status"] == SHADOW_PROMOTED:
        raise WrongDyeConflict("该影子扣留已经班长确认升正，禁止重复升正")

    case = get_case_for_vat(shadow["vat_code"], int(shadow["lot_id"]))
    if not case or int(case["id"]) != int(shadow["case_id"]):
        raise WrongDyeConflict("影子扣留与错染案底不匹配")
    if case.get("resolution") != MODE_YI or case["status"] != STATUS_SHADOW:
        raise WrongDyeConflict(
            f"{RULE_LABEL}：案底当前为 {status_label(case['status'])}，不能按影子扣留升正"
        )

    with session() as conn:
        lot_row = conn.execute(
            "SELECT lot_code FROM yarn_lots WHERE id=?", (int(shadow["lot_id"]),)
        ).fetchone()
        lot_code = lot_row["lot_code"] if lot_row else f"LOT-{shadow['lot_id']}"
        detention_code = _code("DT", lot_code)
        now = utc_now()

        conn.execute("BEGIN IMMEDIATE")
        promote = conn.execute(
            "UPDATE wrong_dye_shadow_book SET status=?, promoted_at=?, promoted_by=? "
            "WHERE id=? AND status=?",
            (SHADOW_PROMOTED, now, actor, int(shadow["id"]), SHADOW_PENDING),
        )
        if promote.rowcount != 1:
            raise WrongDyeConflict("影子扣留状态已被变更，升正中止")
        _inject_fault(fault_after, "promote_claim")

        conn.execute(
            "INSERT INTO wrong_dye_detention_book(detention_code,case_id,shadow_id,"
            "vat_code,lot_id,actor,created_at) VALUES(?,?,?,?,?,?,?)",
            (
                detention_code,
                int(shadow["case_id"]),
                int(shadow["id"]),
                shadow["vat_code"],
                int(shadow["lot_id"]),
                actor,
                now,
            ),
        )
        _inject_fault(fault_after, "detention_insert")

        conn.execute(
            "UPDATE wrong_dye_cases SET status=?, confirmed_by=?, resolved_at=? WHERE id=?",
            (STATUS_DETAINED, actor, now, int(case["id"])),
        )
        _inject_fault(fault_after, "shadow_update")

        append_timeline_event(
            conn,
            int(shadow["lot_id"]),
            "wrong_dye_detain",
            "错染扣留升正（乙）",
            f"影子扣留 {shadow['shadow_code']} 经班长 {actor} 确认，原子升正为正式扣留 "
            f"{detention_code}；染缸 {shadow['vat_code']} 原地扣存，错色不撤出",
            actor,
        )
        _inject_fault(fault_after, "timeline")

    return {
        "ok": True,
        "mode": MODE_YI,
        "mode_label": mode_label(MODE_YI),
        "case_code": case["case_code"],
        "shadow_code": shadow["shadow_code"],
        "detention_code": detention_code,
        "status": STATUS_DETAINED,
        "vat_code": shadow["vat_code"],
        "lot_id": int(shadow["lot_id"]),
    }


def assert_lot_releasable(lot_id: int) -> None:
    """出库签硬闸：错染未裁决 / 影子扣留 / 正式扣留中的批一律禁盖出库签。

    甲已整缸回退的案底不拦（批回到待排缸，由染程未结案等既有闸门继续把关）。
    """
    case = case_for_lot(lot_id)
    if not case:
        return
    status = str(case["status"])
    if status in ACTIVE_STATUSES:
        raise ValueError(
            f"{RULE_LABEL}：纱批 {case.get('lot_code')} 错染处于「{status_label(status)}」"
            f"（案号 {case['case_code']}，实测色 {case['actual_color']}），禁盖出库签"
        )


def assert_no_active_case(vat_code: str, lot_id: int) -> None:
    """染程结案闸：有错染在案且未走到甲回退终态时，禁止结案倒空染程。"""
    case = get_case_for_vat(vat_code, lot_id)
    if case and case.get("status") in ACTIVE_STATUSES:
        raise ValueError(
            f"{RULE_LABEL}：{vat_code} 的错染案 {case['case_code']} 仍在「"
            f"{status_label(case['status'])}」，不得结案清空缸占用"
        )
