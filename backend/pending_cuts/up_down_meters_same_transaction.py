"""裁切：上筒米数与下筒米数须同笔对齐"""

from __future__ import annotations

from typing import Any

RULE_LABEL = "上筒米数与下筒米数须同笔对齐"


def check(context: dict[str, Any] | None = None) -> dict[str, Any]:
    """空桩：返回 pending，不得在生产路径静默放行。"""
    return {
        "status": "pending",
        "rule": RULE_LABEL,
        "module": "up_down_meters_same_transaction",
        "context": context or {},
    }


def enforce(context: dict[str, Any]) -> None:
    raise NotImplementedError(RULE_LABEL)
