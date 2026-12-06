"""裁切：入成品缺染色加络筒双戳"""

from __future__ import annotations

from typing import Any

RULE_LABEL = "入成品缺染色加络筒双戳"


def check(context: dict[str, Any] | None = None) -> dict[str, Any]:
    """空桩：返回 pending，不得在生产路径静默放行。"""
    return {
        "status": "pending",
        "rule": RULE_LABEL,
        "module": "finished_missing_dual_stamp",
        "context": context or {},
    }


def enforce(context: dict[str, Any]) -> None:
    raise NotImplementedError(RULE_LABEL)
