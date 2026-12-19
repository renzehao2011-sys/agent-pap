"""T7 v1.7.2 压力策略（可回溯回收的前置，纯逻辑）。

只做压力读数、窗口和保护带；不直接改写上下文，不调用模型。
未知窗口用 assumed_window 判级（参考实现的假设窗口），窗口已知时保护窗口是
`clamp(window × 5%, 8k, 64k)`；最少保护的最新 N 条由 ContextArchive 再做。
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class PressurePolicy:
    execute_threshold: float = 65.0
    force_threshold: float = 85.0
    assumed_window: int = 128_000
    protect_ratio: float = 0.05
    protect_floor: int = 8_000
    protect_ceiling: int = 64_000
    protected_count: int = 8


DEFAULT_POLICY = PressurePolicy()


@dataclass(frozen=True)
class PressureReading:
    tokens: int
    window: int
    percent: float
    band: str                 # defer | execute | force
    reason: str
    known_window: bool


def _valid_window(value) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        return None
    return int(value)


def pressure_window_tokens(context_window, policy: PressurePolicy = DEFAULT_POLICY) -> int:
    """已知窗口优先，否则用 assumed_window；只用于判级。"""
    return _valid_window(context_window) or int(policy.assumed_window)


def protection_window_tokens(context_window,
                             policy: PressurePolicy = DEFAULT_POLICY) -> int | None:
    """clamp(window × 5%, 8k, 64k)；窗口未知返回 None（只剩计数下限）。"""
    window = _valid_window(context_window)
    if window is None:
        return None
    raw = int(round(window * policy.protect_ratio))
    return max(int(policy.protect_floor), min(int(policy.protect_ceiling), raw))


def pressure(tokens: int | None, context_window=None,
             policy: PressurePolicy = DEFAULT_POLICY) -> PressureReading:
    """把 token 读数转成 defer / execute / force。无 usage 一律 defer。"""
    known = _valid_window(context_window) is not None
    window = pressure_window_tokens(context_window, policy)
    if tokens is None or tokens <= 0:
        return PressureReading(0, window, 0.0, "defer", "no-usage", known)
    pct = tokens / window * 100.0
    if pct >= policy.force_threshold:
        band, reason = "force", "force-threshold"
    elif pct >= policy.execute_threshold:
        band, reason = "execute", "execute-threshold"
    else:
        band, reason = "defer", "below-threshold"
    return PressureReading(int(tokens), window, round(pct, 1), band, reason, known)
