"""出库签盖章、捻度栏、放行闸门。"""
from __future__ import annotations

import secrets
from typing import Any

from backend.cones.service import get_lot
from backend.db import row_to_dict, session, utc_now
from backend.pending_cuts import colorfast_sample_blocks_outbound
from backend.pending_cuts import dye_open_blocks_outbound_release
from backend.pending_cuts import outbound_twist_prefill_before_print
from backend.pending_cuts import sample_yarn_marked_mass_sale
from backend.vats.wrong_dye import assert_lot_releasable


def list_slips(limit: int = 100) -> list[dict[str, Any]]:
    with session() as conn:
        rows = conn.execute(
            "SELECT * FROM outbound_slips ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [row_to_dict(r) for r in rows]  # type: ignore[misc]


def sign_outbound(
    lot_id: int,
    *,
    actor: str,
    twist_value: float | None = None,
    prefill_twist: bool = False,
) -> dict[str, Any]:
    lot = get_lot(lot_id)
    if not lot:
        raise ValueError("纱批不存在")
    # yarncone-10：错染待裁决 / 影子扣留 / 正式扣留中的批，出库签服务硬拒（不只靠页面禁用）
    assert_lot_releasable(lot_id)
    if lot.get("colorfast_pending"):
        raise ValueError(colorfast_sample_blocks_outbound.RULE_LABEL)
    if lot.get("sale_grade") == "sample":
        sample_yarn_marked_mass_sale.check({"lot_id": lot_id})
        raise ValueError(sample_yarn_marked_mass_sale.RULE_LABEL)
    if not lot.get("dye_case_closed"):
        raise ValueError(dye_open_blocks_outbound_release.RULE_LABEL)
    if prefill_twist and twist_value is not None:
        outbound_twist_prefill_before_print.enforce({"lot_id": lot_id})
    slip_code = f"OB-{lot['lot_code']}-{secrets.token_hex(3).upper()}"
    with session() as conn:
        conn.execute(
            "INSERT INTO outbound_slips(lot_id,slip_code,twist_printed,twist_value,dye_stamp_ok,"
            "cone_stamp_ok,signed_at,released) VALUES(?,?,?,?,?,?,?,?)",
            (
                lot_id,
                slip_code,
                1 if twist_value is not None else 0,
                twist_value,
                1,
                1,
                utc_now(),
                1,
            ),
        )
        conn.execute("UPDATE yarn_lots SET status=? WHERE id=?", ("shipped", lot_id))
    return {"ok": True, "slip_code": slip_code, "actor": actor}


def print_twist_on_slip(slip_code: str, twist_value: float) -> dict[str, Any]:
    with session() as conn:
        row = conn.execute(
            "SELECT * FROM outbound_slips WHERE slip_code=?", (slip_code,)
        ).fetchone()
        if not row:
            raise ValueError("出库签不存在")
        if not row["twist_printed"]:
            conn.execute(
                "UPDATE outbound_slips SET twist_printed=1, twist_value=? WHERE slip_code=?",
                (twist_value, slip_code),
            )
        else:
            conn.execute(
                "UPDATE outbound_slips SET twist_value=? WHERE slip_code=?",
                (twist_value, slip_code),
            )
    return {"ok": True, "slip_code": slip_code, "twist_value": twist_value}