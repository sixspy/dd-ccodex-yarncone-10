"""裁切 yarncone-10：错染须整缸回退（甲）或影子扣留（乙）择一。

正确性口径（两边不得混用、账上只留选定的一种结果）：

* 甲 ``jia_rollback`` —— 整缸回退：把染程占用与错色一并撤回，且与正式回退账
  写入放在同一个数据库事务；中途失败则正式回退账零增、占用原样保留。
* 乙 ``yi_detention`` —— 影子扣留：错染只进影子扣留簿，染程栏（缸占用 / 批状态）
  在班长升正前保持零改；班长确认后在同一事务内原子升正为正式扣留态。

同一错染案底只能被一个渠道条件认领（见 ``backend/vats/wrong_dye.py``），
回退账与扣留簿不得叠记；并发争用由 ``BEGIN IMMEDIATE`` + 条件 UPDATE 裁决，
败者抛 :class:`WrongDyeConflict`（HTTP 409）。
"""

from __future__ import annotations

from typing import Any

RULE_LABEL = "错染须整缸回退或影子扣留择一"

# 两种选定口径
MODE_JIA = "jia_rollback"  # 甲：整缸回退
MODE_YI = "yi_detention"  # 乙：影子扣留 → 班长升正
MODES: tuple[str, ...] = (MODE_JIA, MODE_YI)

# 错染案底状态机
STATUS_REPORTED = "reported"  # 错色已登记出账，待裁决
STATUS_SHADOW = "shadow"  # 乙：仅影子扣留簿
STATUS_DETAINED = "detained"  # 乙：班长已确认，正式扣留
STATUS_ROLLED_BACK = "rolled_back"  # 甲：整缸已回退

# 影子扣留簿状态
SHADOW_PENDING = "shadow"
SHADOW_PROMOTED = "promoted"

# 仍在现场、未出最终结果的状态（出库硬闸 / 结案闸据此拦截）
ACTIVE_STATUSES: tuple[str, ...] = (STATUS_REPORTED, STATUS_SHADOW, STATUS_DETAINED)

MODE_LABELS: dict[str, str] = {
    MODE_JIA: "整缸回退（甲）",
    MODE_YI: "影子扣留（乙）",
}

STATUS_LABELS: dict[str, str] = {
    STATUS_REPORTED: "错色待裁决",
    STATUS_SHADOW: "影子扣留·待班长升正",
    STATUS_DETAINED: "正式扣留中",
    STATUS_ROLLED_BACK: "已整缸回退",
}


class WrongDyePolicyError(ValueError):
    """口径违例：请求了未知写法或状态不允许该操作。"""


class WrongDyeConflict(WrongDyePolicyError):
    """择一冲突：该缸错染已被另一渠道/另一笔请求裁决，禁止叠记。"""


class WrongDyeFault(RuntimeError):
    """故障注入标记：失败测用来模拟事务写到一半中断。"""


def mode_label(mode: str | None) -> str:
    if not mode:
        return "未裁决"
    return MODE_LABELS.get(mode, mode)


def status_label(status: str | None) -> str:
    if not status:
        return "未知"
    return STATUS_LABELS.get(status, status)


def check(context: dict[str, Any] | None = None) -> dict[str, Any]:
    """裁切登记探针：f10 已由 backend/vats/wrong_dye.py 落地硬闸。"""
    return {
        "status": "implemented",
        "rule": RULE_LABEL,
        "module": "wrong_dye_rollback_or_shadow",
        "modes": list(MODES),
        "context": context or {},
    }


def enforce(context: dict[str, Any]) -> None:
    """生产路径硬闸：校验本次裁决与既有口径不混用。

    context 字段：
      requested_mode: 本次请求的写法（MODE_JIA / MODE_YI）
      existing_resolution: 案底已选定的口径（None 表示尚未裁决）
      repeat: 是否为同一口径的重复入账（可选）
    """
    requested = context.get("requested_mode")
    if requested not in MODES:
        raise WrongDyePolicyError(f"{RULE_LABEL}：未知裁决写法 {requested!r}")
    existing = context.get("existing_resolution")
    if existing is not None and existing != requested:
        raise WrongDyeConflict(
            f"{RULE_LABEL}：该缸错染已按「{mode_label(existing)}」落账，"
            f"不得再走「{mode_label(requested)}」；回退账与扣留簿禁止叠记"
        )
    if existing == requested and context.get("repeat"):
        raise WrongDyeConflict(
            f"{RULE_LABEL}：该缸已按「{mode_label(requested)}」裁决，禁止重复入账"
        )
