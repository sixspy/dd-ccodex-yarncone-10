"""裁切：筒管未对位禁记络筒米数"""

from __future__ import annotations

from typing import Any

RULE_LABEL = "筒管未对位禁记络筒米数"


def check(context: dict[str, Any] | None = None) -> dict[str, Any]:
    """空桩：返回 pending，不得在生产路径静默放行。"""
    return {
        "status": "pending",
        "rule": RULE_LABEL,
        "module": "bobbin_misalign_blocks_meters",
        "context": context or {},
    }


def enforce(context: dict[str, Any]) -> None:
    raise NotImplementedError(RULE_LABEL)
