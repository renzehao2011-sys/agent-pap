"""select_tools.py —— 按任务排序工具，别把整个工具库塞进上下文。

【状态：当前不在生产路径，有实验与测试支撑】

`runner.py` 里工具是直接写进 system 段的，**不经过本模块**。全仓调用方只有
`experiments/tool_prune.py` 与 `tests/test_select_tools.py`。

保留它是因为：它记录了「工具该不该按任务裁剪」的早期问题与后续复核，
而且红线测试守着「选择结果不许进 system」。

**不要以为它在跑。** 见 docs/DELETION_AUDIT.md。

原描述：按任务选工具子集，别把整个工具库塞进上下文。

真实仓库有几十个工具，单条任务通常只需 2–3 个。全量注入的代价不是字节，是**注意力**：
模型要在 30 个无关工具里确认「我该用哪个」，每多一个都在稀释对任务本身的推理。

红线（tests/test_select_tools.py 强制）：选择结果只住在**任务输入侧**。
它不得出现在任何 build_system() 产物里 —— 一旦进了 system，就等于按任务改写 system，
前缀缓存全废，v_lean 的字节锁定也被打破。

设计上的四条保守选择：
1. 一个都没命中就回退全量，不猜。选错工具的代价比多给几个高。
2. 只按 triggers 精确匹配，不做模糊相似度。可解释、可测、不依赖模型。
3. **默认不裁剪**（limit=None）：排序是安全的，裁剪没有依据。
4. 需要按任务裁剪时用 `select_with_core`：`observe`/`act`/`verify`
   是能力边界，永远优先保留；只追加触发器命中的其它工具。

第 3 条的由来：原默认 limit=3 没测过。早期 experiments/tool_prune.py 只存档了
full 与 selected 两条件；selected 实际只留 act（把 observe/verify 也砍了），
报 30/30 → 26/30。2026-12-21 的 90-call 复核（full/core/selected）三者均 30/30，
但 selected 在这批 coupon 任务上等于 core：只验证了“保留核心后删无关工具不掉 PASS”，
没有验证核心外智能选择。见 docs/TOOL_PRUNING_RECHECK.md。

需要裁剪时显式传 limit，并自己承担风险。
"""
from __future__ import annotations

from typing import Iterable


CORE_TOOLS = ("observe", "act", "verify")


def score(task: str, spec: dict) -> int:
    """命中几个触发词。只数命中个数，不做加权 —— 加权需要调参，这里没有调参的预算。"""
    triggers: Iterable[str] = spec.get("triggers", ())
    return sum(1 for t in triggers if t and t in task)


def select_tools(task: str, tools: dict, limit: int | None = None) -> list[str]:
    """按任务文本选工具，返回按得分降序的名字列表。

    limit=None（默认）→ 不裁剪，命中的全给（只是排了序）。
    limit=N → 只取前 N 个（limit=0 返回空列表；limit=None 不截断）。**没有实测依据，用时自己承担风险。**

    命中 0 个 → 返回空列表，调用方应回退全量（见 select_or_all）。
    """
    scored = [(score(task, spec), name) for name, spec in tools.items()]
    hit = [(s, n) for s, n in scored if s > 0]
    if not hit:
        return []
    hit.sort(key=lambda x: (-x[0], x[1]))       # 同分按名字，保证确定性
    names = [n for _, n in hit]
    return names[:limit] if limit is not None else names


def select_or_all(task: str, tools: dict, limit: int | None = None) -> list[str]:
    """选了就用选的；一个都没命中就回退全量。"""
    picked = select_tools(task, tools, limit)
    return picked or sorted(tools)


def select_with_core(task: str, tools: dict, limit: int | None = None,
                     core: Iterable[str] = CORE_TOOLS) -> list[str]:
    """任务选择但永不丢能力边界：核心工具优先，命中工具追加在后。

    ``limit`` 限制总返回数，但不会截掉 tools 中已存在的核心工具；
    若 limit 小于核心数，则至少返回全部核心工具。
    """
    core_names = [name for name in core if name in tools]
    picked = [name for name in select_tools(task, tools)
              if name not in core_names]
    names = core_names + picked
    if limit is not None:
        names = names[:max(int(limit), len(core_names))]
    return names


def render(task: str, tools: dict, limit: int | None = None) -> str:
    """渲染成 user 侧的一段。只给名字和一句话描述，不给 args schema。

    args 是给真正要调用工具的运行时的，文本生成阶段用不上，带上只是噪声。
    """
    names = select_or_all(task, tools, limit)
    lines = [f"- {n}: {tools[n].get('desc_cn', '')}" for n in names]
    return "\n".join(lines)
