"""裁切：纱批归档后禁改捻度点"""

from __future__ import annotations

from typing import Any

RULE_LABEL = "纱批归档后禁改捻度点"


def check(context: dict[str, Any] | None = None) -> dict[str, Any]:
    """空桩：返回 pending，不得在生产路径静默放行。"""
    return {
        "status": "pending",
        "rule": RULE_LABEL,
        "module": "archived_lot_blocks_twist_edit",
        "context": context or {},
    }


def enforce(context: dict[str, Any]) -> None:
    raise NotImplementedError(RULE_LABEL)
