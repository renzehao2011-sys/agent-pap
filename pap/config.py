"""参数覆盖层：读 `config/params.json`，覆盖代码默认常量。

## 为什么需要它

Heavy 线（`heavy/search/`）搜出的参数要能交给 Light 线用，但 Light 线
**不许 import heavy**（见 `docs/TWO_LINES.md`）。所以交界只能是纯数据：
Heavy 写 JSON，Light 读 JSON。

## 设计要点

1. **没有配置文件时行为完全不变** —— 这是向后兼容的底线。
2. **未知键要告警，不能静默忽略** —— 拼错键名静默失效是本项目的经典错误形状
   （ERR-023：账本字段全是 0，谁都没发现）。
3. **不缓存** —— 参数在进程启动时读一次即可，但测试里要能反复改文件，
   所以每次调用都重新读（文件很小，代价可忽略）。

## 加载顺序

    代码默认值  →  config/params.json  →  环境变量  →  CLI 参数

本模块只负责第二层。环境变量散落在各模块（PAP_GUARD_BASE 等），
CLI 参数在入口处理。
"""
from __future__ import annotations

import json
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_PATH = ROOT / "config" / "params.json"


def _path() -> pathlib.Path:
    """当前生效的配置文件路径。

    `PAP_CONFIG` 可覆盖 —— 测试必须能隔离，否则项目根目录里放一个
    params.json 就会改变全部测试的行为（实测：ANCHOR_MIN_LINES=99
    让 5 个 runner 测试红）。
    """
    import os
    env = os.environ.get("PAP_CONFIG")
    return pathlib.Path(env) if env else DEFAULT_PATH

# 允许被覆盖的键。新增可调参数时在这里登记，否则 payload 里的该键会被忽略。
# 表外键一律告警：宁可吵，不要静默失效。
OVERRIDABLE: dict[str, str] = {
    "ANCHOR_MIN_LINES": "executor.ANCHOR_MIN_LINES",
    "MAX_DETAIL_BYTES": "executor.MAX_DETAIL_BYTES",
    "BIG_FILE_LINES": "runner.BIG_FILE_LINES",
    "MAX_BAD_RETRY": "runner.MAX_BAD_RETRY",
    "context_budget_tokens": "runner L3 展开预算（T7）",
    "context_protected_tokens": "ContextArchive 保护窗口（T7）",
    "guard_budget_base": "runner.guard_budget(base)",
    "progress_max_bytes": "progress.MAX_BYTES",
    "progress_max_lines": "progress.MAX_LINES",
    "session_threshold": "session.THRESHOLD",
    "claims_ttl_steps": "claims.append(ttl_steps)",
    "test_roi_window": "ledger.test_roi(window)",
    "step_run_budget": "step_run.BUDGET",
    "observe_repeat": "runner 的 observe 同一目标上限",
    "scope_warn_lines": "runner 单次改动超过几行记 scope_warns",
    "reasoning_watch": "reasoning_growth.WATCH",
    "reasoning_inflate": "reasoning_growth.INFLATE",
}

_warned: set[str] = set()

# 缓存：参数在进程生命周期内不变（改 params.json 要重启，或调 reload()）。
# 不加缓存的话，executor/runner 里几十个热路径每次都要读文件 + json 解析。
_cache: dict | None = None


def reload() -> None:
    """清缓存。测试和调参页面改完 params.json 后要调它。"""
    global _cache
    _cache = None


def check_compat(meta: dict, current: str | None = None) -> list[str]:
    """检查 Heavy 产物声明的 light_version 与当前版本是否匹配。

    为什么需要：Heavy 线搜出的参数是**针对某个 Light 版本**的组合。
    v1.6 搜出来的 `ANCHOR_MIN_LINES=48` 拿到 v1.9 上可能反而变差——
    因为中间的机制变了（比如锚点格式改了）。

    不匹配只告警，不拒绝加载：用户可能就想试。但**必须说出来**，
    否则「参数为什么不如预期」会变成一个查不出来的谜。
    """
    from pap import __version__ as cur
    current = current or cur
    declared = (meta or {}).get("light_version")
    if not declared:
        return ["params.json 未声明 light_version，无法判断是否适配当前版本"]
    # 只比主次版本：补丁号不影响参数语义
    def mm(v: str) -> tuple[int, ...]:
        parts = str(v).lstrip("v").split(".")
        return tuple(int(x) for x in parts[:2] if x.isdigit())
    d, c = mm(declared), mm(current)
    if d != c:
        return [f"params.json 是为 light {declared} 搜的，当前是 {current}；"
                f"参数可能不适配，建议重搜或核对变更"]
    return []


def load(path: str | pathlib.Path | None = None) -> tuple[dict, list[str]]:
    """读覆盖值。返回 (有效覆盖, 告警列表)。

    - 文件不存在 → 空覆盖（代码默认值生效），**不算告警**
    - 文件损坏 → 空覆盖 + 告警
    - 未知键 → 丢弃 + 告警
    """
    p = pathlib.Path(path) if path else _path()
    notes: list[str] = []
    if not p.exists():
        return {}, notes
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        return {}, [f"{p.name} 读取失败（{type(exc).__name__}），回退代码默认值"]
    if not isinstance(raw, dict):
        return {}, [f"{p.name} 顶层必须是对象，实际是 {type(raw).__name__}"]

    out: dict = {}
    for k, v in raw.items():
        if k == "_meta":
            notes.extend(check_compat(v if isinstance(v, dict) else {}))
            continue
        if k.startswith("_"):
            continue
        if k not in OVERRIDABLE:
            notes.append(f"{p.name} 里的未知键 {k!r} 已忽略（不在 OVERRIDABLE 表里）")
            continue
        out[k] = v
    return out, notes


def get(key: str, default):
    """取一个覆盖值；没有就用 default。

    有缓存——热路径（executor/runner）会反复调它。
    """
    global _cache
    if _cache is None:
        _cache, _ = load()
    return _cache.get(key, default)


def env_or(key: str, default):
    """覆盖值优先，其次同名的 PAP_ 环境变量，最后 default。

    高优先级在前：config/params.json > 环境变量 > 代码默认。
    （与文档里的顺序一致：配置是 Heavy 线精心搜出来的，应该压过随手设的 env。）
    """
    global _cache
    if _cache is None:
        _cache, _ = load()
    if key in _cache:
        return _cache[key]
    env = os.environ.get("PAP_" + key.upper())
    return env if env is not None else default
