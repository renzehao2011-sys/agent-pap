"""档位：保守档 / 标准档。

判据只有一条：**这个优化做错了，失败是「立刻能发现」还是「静默扩散」？**

    立刻能发现  → 标准档可以用
    静默扩散    → 只能在保守档里用可逆动作

详见 docs/GRADED_OPTIMIZATION.md。

默认 conservative。理由同项目其他默认值：默认值决定了 90% 的使用场景，
而这里选错的代价是「悄悄变坏」。
"""
from __future__ import annotations

import os

CONSERVATIVE = "conservative"
STANDARD = "standard"
_VALID = (CONSERVATIVE, STANDARD)

#: 当前档位。默认保守。
PROFILE = (os.environ.get("PAP_PROFILE") or CONSERVATIVE).strip().lower()

#: 保守档禁止的动作。这些动作的共同点：做错了**不会报错**。
#: 名字即语义，调用处必须显式问 allow()。
RISKY_ACTIONS = {
    "auto_trim_context": "自动裁剪历史——裁掉的约束不会报错，只会让模型悄悄变得不一致",
    "auto_drop_original": "摘要后丢弃原文——某天要回溯时已经没有了",
    "auto_remove_tools": "自动移除工具——模型会说「做不到」，而你不会知道是被剪了",
    "auto_disable_tools": "自动禁用工具——同上",
    "self_grade_pass": "同一上下文自评通过——红线，任何档位都不许",
    "score_threshold_pass": "自我打分≥X 就通过——分数是自证的，不是证据",
    "skip_bidirectional_verify": "跳过双向验证——只证明对的时候绿，不证明错的时候红",
}

#: 红线：任何档位都不放行。单列出来是为了让调用处能区分
#: 「档位不够」和「永远不行」。
RED_LINES = {"self_grade_pass", "score_threshold_pass", "skip_bidirectional_verify"}


class Violation(RuntimeError):
    """越档或触线。"""


def current() -> str:
    return PROFILE if PROFILE in _VALID else CONSERVATIVE


def is_conservative() -> bool:
    return current() == CONSERVATIVE


def is_standard() -> bool:
    return current() == STANDARD


def allow(action: str) -> bool:
    """这个动作在当前档位下允许吗。

    未登记的动作一律**不允许**——新增的危险动作必须先登记，
    而不是默认放行。默认放行是静默扩散的来源。
    """
    if action in RED_LINES:
        return False
    if action not in RISKY_ACTIONS:
        return False
    return is_standard()


def require(action: str) -> None:
    """不允许就抛，带上理由。"""
    if allow(action):
        return
    if action in RED_LINES:
        raise Violation(
            f"红线动作 {action!r} 任何档位都不放行：{RISKY_ACTIONS[action]}")
    if action not in RISKY_ACTIONS:
        raise Violation(
            f"未登记的动作 {action!r}。危险动作必须先写进 RISKY_ACTIONS 才能用——"
            f"默认放行是静默扩散的来源")
    raise Violation(
        f"动作 {action!r} 需要标准档（当前 {current()}）：{RISKY_ACTIONS[action]}")


def describe() -> str:
    """给诊断用的一句话。"""
    tag = "保守档" if is_conservative() else "标准档"
    return f"{current()}（{tag}）"
