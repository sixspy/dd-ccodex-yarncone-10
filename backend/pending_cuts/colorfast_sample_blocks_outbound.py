"""裁切：色牢度样未回禁盖出库签"""

from __future__ import annotations

from typing import Any

RULE_LABEL = "色牢度样未回禁盖出库签"


def check(context: dict[str, Any] | None = None) -> dict[str, Any]:
    """空桩：返回 pending，不得在生产路径静默放行。"""
    return {
        "status": "pending",
        "rule": RULE_LABEL,
        "module": "colorfast_sample_blocks_outbound",
        "context": context or {},
    }


def enforce(context: dict[str, Any]) -> None:
    raise NotImplementedError(RULE_LABEL)
