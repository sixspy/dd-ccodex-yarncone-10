"""从 fixtures 灌库。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from backend.auth import ensure_seed_user
from backend.db import init_db, session, utc_now

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "seed.json"


def load_seed(path: Path | None = None) -> dict[str, Any]:
    init_db()
    ensure_seed_user()
    data = json.loads((path or FIXTURE).read_text(encoding="utf-8"))
    with session() as conn:
        conn.execute("DELETE FROM dye_timeline")
        conn.execute("DELETE FROM tension_readings")
        conn.execute("DELETE FROM outbound_slips")
        conn.execute("DELETE FROM yarn_lots")
        conn.execute("DELETE FROM vat_registry")
        for vat in data.get("vats", []):
            conn.execute(
                "INSERT INTO vat_registry(vat_code,capacity_kg,valve_feedback_ok,occupied_lot_id,occupied_since) "
                "VALUES(?,?,?,?,?)",
                (
                    vat["vat_code"],
                    vat["capacity_kg"],
                    1 if vat.get("valve_feedback_ok", True) else 0,
                    None,
                    None,
                ),
            )
        lot_id_map: dict[str, int] = {}
        for lot in data.get("lots", []):
            created = lot.get("created_at") or utc_now()
            conn.execute(
                "INSERT INTO yarn_lots(lot_code,color_name,fiber_blend,target_twist_cpm,moisture_pct,"
                "colorfast_pending,archived,sale_grade,upper_meters,lower_meters,meters_txn_id,vat_code,"
                "dye_case_closed,status,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    lot["lot_code"],
                    lot["color_name"],
                    lot["fiber_blend"],
                    lot["target_twist_cpm"],
                    lot["moisture_pct"],
                    1 if lot.get("colorfast_pending", False) else 0,
                    1 if lot.get("archived", False) else 0,
                    lot.get("sale_grade", "mass"),
                    lot.get("upper_meters"),
                    lot.get("lower_meters"),
                    lot.get("meters_txn_id"),
                    lot.get("vat_code"),
                    1 if lot.get("dye_case_closed", False) else 0,
                    lot["status"],
                    created,
                ),
            )
            rid = conn.execute(
                "SELECT id FROM yarn_lots WHERE lot_code=?", (lot["lot_code"],)
            ).fetchone()
            lot_id_map[lot["lot_code"]] = int(rid["id"])
            for ev in lot.get("timeline", []):
                conn.execute(
                    "INSERT INTO dye_timeline(lot_id,seq,event_kind,title,detail,occurred_at,actor) "
                    "VALUES(?,?,?,?,?,?,?)",
                    (
                        lot_id_map[lot["lot_code"]],
                        ev["seq"],
                        ev["event_kind"],
                        ev["title"],
                        ev["detail"],
                        ev.get("occurred_at", created),
                        ev.get("actor", "seed"),
                    ),
                )
        for vat in data.get("vats", []):
            occ_code = vat.get("occupied_lot_code")
            if occ_code and occ_code in lot_id_map:
                conn.execute(
                    "UPDATE vat_registry SET occupied_lot_id=?, occupied_since=? WHERE vat_code=?",
                    (lot_id_map[occ_code], utc_now(), vat["vat_code"]),
                )
        for tr in data.get("tension_readings", []):
            code = tr["lot_code"]
            if code not in lot_id_map:
                continue
            conn.execute(
                "INSERT INTO tension_readings(lot_id,creel_side,reading_cn,captured_at,shift_estimate_used) "
                "VALUES(?,?,?,?,0)",
                (
                    lot_id_map[code],
                    tr["creel_side"],
                    tr.get("reading_cn"),
                    tr.get("captured_at", utc_now()),
                ),
            )
    return {"lots": len(lot_id_map), "vats": len(data.get("vats", []))}