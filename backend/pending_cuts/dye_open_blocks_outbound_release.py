"""裁切：染程未结案禁放行出库"""

from __future__ import annotations

from typing import Any

RULE_LABEL = "染程未结案禁放行出库"


def check(context: dict[str, Any] | None = None) -> dict[str, Any]:
    """空桩：返回 pending，不得在生产路径静默放行。"""
    return {
        "status": "pending",
        "rule": RULE_LABEL,
        "module": "dye_open_blocks_outbound_release",
        "context": context or {},
    }


def enforce(context: dict[str, Any]) -> None:
    raise NotImplementedError(RULE_LABEL)
