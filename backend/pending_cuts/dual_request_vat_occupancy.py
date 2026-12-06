"""裁切：双请求抢染缸占用"""

from __future__ import annotations

from typing import Any

RULE_LABEL = "双请求抢染缸占用"


def check(context: dict[str, Any] | None = None) -> dict[str, Any]:
    """空桩：返回 pending，不得在生产路径静默放行。"""
    return {
        "status": "pending",
        "rule": RULE_LABEL,
        "module": "dual_request_vat_occupancy",
        "context": context or {},
    }


def enforce(context: dict[str, Any]) -> None:
    raise NotImplementedError(RULE_LABEL)
