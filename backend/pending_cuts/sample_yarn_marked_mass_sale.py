"""裁切：试样纱被库页标成量产可售"""

from __future__ import annotations

from typing import Any

RULE_LABEL = "试样纱被库页标成量产可售"


def check(context: dict[str, Any] | None = None) -> dict[str, Any]:
    """空桩：返回 pending，不得在生产路径静默放行。"""
    return {
        "status": "pending",
        "rule": RULE_LABEL,
        "module": "sample_yarn_marked_mass_sale",
        "context": context or {},
    }


def enforce(context: dict[str, Any]) -> None:
    raise NotImplementedError(RULE_LABEL)
