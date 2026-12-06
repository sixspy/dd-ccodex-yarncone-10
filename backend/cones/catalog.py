"""纱批目录导出与批号规范（只读）。"""
from __future__ import annotations

import re
from typing import Any

from backend.cones.service import list_lots
from backend.domain.dye_metrology import hue_for_color, package_code_for_status, twist_grade

_LOT_RE = re.compile(r"^YC-\d{4}-\d{2}$")


def validate_lot_code(code: str) -> bool:
    return bool(_LOT_RE.match(code))


def export_catalog_rows(limit: int = 500) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for lot in list_lots(limit=limit):
        rows.append(
            {
                "lot_code": lot["lot_code"],
                "color_name": lot["color_name"],
                "status_pkg": package_code_for_status(lot["status"]),
                "twist_grade": twist_grade(float(lot["target_twist_cpm"])),
                "hue": hue_for_color(lot["color_name"]),
                "moisture_pct": lot["moisture_pct"],
            }
        )
    return rows


def group_by_color(limit: int = 500) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = {}
    for lot in list_lots(limit=limit):
        grouped.setdefault(lot["color_name"], []).append(lot["lot_code"])
    return grouped


def catalog_csv_lines(limit: int = 200) -> list[str]:
    header = "lot_code,color_name,status,twist_cpm,moisture"
    lines = [header]
    for lot in list_lots(limit=limit):
        lines.append(
            f"{lot['lot_code']},{lot['color_name']},{lot['status']},"
            f"{lot['target_twist_cpm']},{lot['moisture_pct']}"
        )
    return lines


def filter_by_fiber_keyword(keyword: str, limit: int = 200) -> list[dict[str, Any]]:
    kw = keyword.strip()
    if not kw:
        return list_lots(limit=limit)
    return [l for l in list_lots(limit=limit) if kw in l.get("fiber_blend", "")]