"""裁切：含水超标禁上络筒"""

from __future__ import annotations

from typing import Any

RULE_LABEL = "含水超标禁上络筒"


def check(context: dict[str, Any] | None = None) -> dict[str, Any]:
    """空桩：返回 pending，不得在生产路径静默放行。"""
    return {
        "status": "pending",
        "rule": RULE_LABEL,
        "module": "moisture_over_limit_blocks_winding",
        "context": context or {},
    }


def enforce(context: dict[str, Any]) -> None:
    raise NotImplementedError(RULE_LABEL)
