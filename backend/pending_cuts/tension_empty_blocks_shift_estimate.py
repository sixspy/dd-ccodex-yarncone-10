"""裁切：张力仪空读禁用班末估算顶替"""

from __future__ import annotations

from typing import Any

RULE_LABEL = "张力仪空读禁用班末估算顶替"


def check(context: dict[str, Any] | None = None) -> dict[str, Any]:
    """空桩：返回 pending，不得在生产路径静默放行。"""
    return {
        "status": "pending",
        "rule": RULE_LABEL,
        "module": "tension_empty_blocks_shift_estimate",
        "context": context or {},
    }


def enforce(context: dict[str, Any]) -> None:
    raise NotImplementedError(RULE_LABEL)
