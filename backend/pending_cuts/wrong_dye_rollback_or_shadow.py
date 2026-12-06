"""裁切：错染须整缸回退或影子扣留择一"""

from __future__ import annotations

from typing import Any

RULE_LABEL = "错染须整缸回退或影子扣留择一"


def check(context: dict[str, Any] | None = None) -> dict[str, Any]:
    """空桩：返回 pending，不得在生产路径静默放行。"""
    return {
        "status": "pending",
        "rule": RULE_LABEL,
        "module": "wrong_dye_rollback_or_shadow",
        "context": context or {},
    }


def enforce(context: dict[str, Any]) -> None:
    raise NotImplementedError(RULE_LABEL)
