"""裁切：出库签未印前捻度栏禁预填"""

from __future__ import annotations

from typing import Any

RULE_LABEL = "出库签未印前捻度栏禁预填"


def check(context: dict[str, Any] | None = None) -> dict[str, Any]:
    """空桩：返回 pending，不得在生产路径静默放行。"""
    return {
        "status": "pending",
        "rule": RULE_LABEL,
        "module": "outbound_twist_prefill_before_print",
        "context": context or {},
    }


def enforce(context: dict[str, Any]) -> None:
    raise NotImplementedError(RULE_LABEL)
