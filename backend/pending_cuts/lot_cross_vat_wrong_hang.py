"""裁切：纱批号跨缸错挂致错源"""

from __future__ import annotations

from typing import Any

RULE_LABEL = "纱批号跨缸错挂致错源"


def check(context: dict[str, Any] | None = None) -> dict[str, Any]:
    """空桩：返回 pending，不得在生产路径静默放行。"""
    return {
        "status": "pending",
        "rule": RULE_LABEL,
        "module": "lot_cross_vat_wrong_hang",
        "context": context or {},
    }


def enforce(context: dict[str, Any]) -> None:
    raise NotImplementedError(RULE_LABEL)
