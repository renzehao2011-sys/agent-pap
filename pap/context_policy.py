"""上下文保留信号：把 claims / progress / 自审查结果转成优先级（T7）。

这是 context（L2）与 L3 模块之间的适配层（L4）：
context 本身不认识 claims/audit；它只接受 pin/boost/protect 这类信号。
这样低层不会被高层反向依赖，也方便未来 T15 的检查点审查接入。

安全边界：
- 自审查（audit）只是**调整压缩力度与优先级**的信号，不是事实来源；
  claims 的状态 / 文件证据才是。任何信号都不能删除原文（ContextArchive
  只改状态，expand(id) 永远返回原文）。
- 结果不确定或自审发现异常时，默认更保守：保护窗口加倍。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from pap import claims as C
from pap import progress as P
from pap.context import ContextArchive, DEFAULT_PROTECTED_TOKENS

_CLAIM_ID = re.compile(r"c_\d{3}")
_NON_FINDING = ("PASS", "OK", "N/A")


@dataclass
class RetentionSignals:
    """给 ContextArchive 的保留调整。

    pin/boost 的 key 由调用方在 add(..., key=...) 时写入（路径 / claim id）。
    cut_terms 是 progress.CUT 里的路径片段，按子串降低优先级。
    """

    pin: set[str] = field(default_factory=set)
    boost: dict[str, int] = field(default_factory=dict)
    cut_terms: set[str] = field(default_factory=set)
    protect_tokens: int | None = None
    dedupe: bool = True


def _files(row: Any) -> list[str]:
    raw = row.get("files") if hasattr(row, "get") else row["files"]
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return []
    return [str(x) for x in data] if isinstance(data, list) else []


def _cut_terms(progress: dict) -> set[str]:
    terms: set[str] = set()
    for line in progress.get("cut", []):
        body = line.lstrip("- ").strip().replace("／", "/")
        for part in body.split("/"):
            part = part.strip().strip("*")
            if len(part) >= 3:
                terms.add(part)
    return terms


def _verdict_parts(verdict: Any) -> tuple[dict, str | None]:
    if verdict is None:
        return {}, None
    if isinstance(verdict, dict):
        return dict(verdict.get("checks") or {}), verdict.get("action")
    return dict(getattr(verdict, "checks", {}) or {}), getattr(verdict, "action", None)


def signals_from(conn, progress_text: str, verdict: Any = None, *,
                 base_protected_tokens: int = DEFAULT_PROTECTED_TOKENS) -> RetentionSignals:
    """从 claims 表 + PROGRESS + audit 结果生成保留信号。

    verdict 可以是一个 audit.Verdict，也可以是 {"checks": {...}, "action": ...}。
    自审查失败（任何非 PASS 检查或 action 不是 PROCEED）→ 保护窗口加倍；
    STALE / due 的 claim 及其证据文件 pin；NOW/DONE 引用的 claim 加权；
    CUT 片段降权。
    """
    out = RetentionSignals()
    prog = P.parse(progress_text or "")

    rows = [dict(r) for r in conn.execute(
        "SELECT id,status,files FROM claims").fetchall()]
    files_by_claim = {str(row["id"]): _files(row) for row in rows}

    for row in rows:
        if row["status"] == C.STALE:
            cid = str(row["id"])
            out.pin.add(cid)
            out.pin.update(files_by_claim.get(cid, []))

    for row in C.due(conn):
        cid = str(row["id"])
        out.pin.add(cid)
        out.pin.update(_files(row))

    active: set[str] = set(_CLAIM_ID.findall(prog.get("NOW", "") or ""))
    for line in prog.get("done", []):
        active.update(_CLAIM_ID.findall(line))
    for cid in active:
        out.boost[cid] = out.boost.get(cid, 0) + 10
        for path in files_by_claim.get(cid, []):
            out.boost[path] = out.boost.get(path, 0) + 5

    out.cut_terms = _cut_terms(prog)

    checks, action = _verdict_parts(verdict)
    finding = any(v not in _NON_FINDING for v in checks.values())
    if finding or (action is not None and action != "PROCEED"):
        out.protect_tokens = max(1, int(base_protected_tokens) * 2)
    else:
        out.protect_tokens = int(base_protected_tokens)
    return out


def apply_signals(archive: ContextArchive, signals: RetentionSignals) -> None:
    """把信号应用到 archive；只改 pin/importance/状态，不改原文。"""
    if signals.protect_tokens is not None:
        archive.protected_tokens = max(0, int(signals.protect_tokens))
    for entry in archive.entries():
        if entry.state != "live" or not entry.key:
            continue
        if entry.key in signals.pin:
            archive.pin([entry.id])
        delta = signals.boost.get(entry.key)
        if delta:
            archive.boost([entry.id], delta)
        if any(term in entry.key for term in signals.cut_terms):
            archive.boost([entry.id], -10)
    if signals.dedupe:
        archive.drop_duplicates()
