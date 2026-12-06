"""班次看板聚合。"""
from __future__ import annotations

from typing import Any

from backend.db import session
from backend.workflow.lifecycle import bench_digest, lot_health_snapshot


def vat_occupancy_rows() -> list[dict[str, Any]]:
    with session() as conn:
        rows = conn.execute(
            """
            SELECT v.vat_code, v.occupied_lot_id, l.lot_code, l.color_name, l.status
            FROM vat_registry v
            LEFT JOIN yarn_lots l ON l.id = v.occupied_lot_id
            ORDER BY v.vat_code
            """
        ).fetchall()
    return [
        {
            "vat_code": r["vat_code"],
            "occupied": r["occupied_lot_id"] is not None,
            "lot_code": r["lot_code"],
            "color_name": r["color_name"],
            "status": r["status"],
        }
        for r in rows
    ]


def hotspot_lots(limit: int = 8) -> list[dict[str, Any]]:
    digest = bench_digest()
    lots = []
    with session() as conn:
        rows = conn.execute(
            "SELECT id FROM yarn_lots ORDER BY moisture_pct DESC LIMIT ?", (limit,)
        ).fetchall()
    for r in rows:
        lots.append(lot_health_snapshot(int(r["id"])))
    digest["hotspots"] = lots
    return lots


def full_shift_board() -> dict[str, Any]:
    return {
        "digest": bench_digest(),
        "vats": vat_occupancy_rows(),
        "hotspots": hotspot_lots(),
    }