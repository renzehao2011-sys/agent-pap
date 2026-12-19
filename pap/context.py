"""上下文归档与分层（T7 v1.7.0 核心）。

这是从 `@elvisw/dsh-magic-context` 0.18.16 的 `compartments` / 回收思路
迁过来的**无宿主依赖**内核，但先修了它两个会在长上下文下丢内容的点：

1. 压缩段必须能被 id 直接 expand；不再要求模型知道内部日志 seq。
2. baseline 预算选择阶段「新/重要优先」，渲染阶段再按时间序；放不下的段
   列进 `omitted`，**不静默丢**。

不在这里做的：LLM 生成摘要、压力阈值、回收 band、DSH surface 接缝。
"""
from __future__ import annotations

import re
import json
import os
import pathlib
from dataclasses import dataclass, field

from pap import code_anchors

SCHEMA_VERSION = 1
DEFAULT_PROTECTED_TOKENS = 8000
TIERS = ("p1", "p2", "p3", "p4")
_REF_RE = re.compile(r"^§([EC])(\d+)§$")
_TERM_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\d+|[\u4e00-\u9fff]+")


def estimate_tokens(text: str) -> int:
    """与参考实现一致：字符数 / 4，向上取整，最小 1。"""
    return max(1, (len(text) + 3) // 4)


@dataclass
class ContextEntry:
    id: int
    kind: str
    raw: str
    tokens: int
    importance: int = 0
    state: str = "live"                 # live | dropped | compacted
    key: str = ""                       # 路径 / claim id 等，供策略匹配
    pinned: bool = False                # 重要信息：不回收（仍可 compact）


@dataclass
class Compartment:
    id: int
    covered: tuple[int, ...]
    tiers: dict[str, str]
    importance: int = 50
    created: int = 0
    facts: tuple[tuple[str, str], ...] = ()
    events: tuple[str, ...] = ()


@dataclass(frozen=True)
class ObservationLevels:
    """四级观察：L0 pointer / L1 summary / L2 anchors / L3 full。"""

    pointer: str
    summary: str
    anchors: str
    full: str


@dataclass
class RetentionSignals:
    """外部状态层给的保留调整（claims / progress / audit）。

    类型放在 L2，runner 才可以在不 import L4 的情况下接收它。
    """

    pin: set[str] = field(default_factory=set)
    boost: dict[str, int] = field(default_factory=dict)
    cut_terms: set[str] = field(default_factory=set)
    protect_tokens: int | None = None
    dedupe: bool = True


@dataclass(frozen=True)
class EntrySelection:
    """一段渲染窗口的条目选择结果；omitted 必须非静默。"""

    included: tuple[int, ...]
    omitted: tuple[int, ...]
    protected: tuple[int, ...]


@dataclass(frozen=True)
class SearchHit:
    pointer: str
    kind: str
    score: int
    snippet: str


@dataclass(frozen=True)
class SearchResult:
    query: str
    hits: tuple[SearchHit, ...]
    omitted: tuple[str, ...]
    total: int


def observation_levels(pointer: str, src: str) -> ObservationLevels:
    """为一段源码生成四级视图；不在这里改归档状态。"""
    try:
        anchors = code_anchors.anchors(src)
    except SyntaxError:
        anchors = ""
    return ObservationLevels(pointer, code_anchors.summary(src), anchors, src)


def _parse_ref(ref) -> tuple[str, int]:
    if isinstance(ref, int):
        return "E", ref
    s = str(ref).strip()
    m = _REF_RE.match(s)
    if m:
        return m.group(1), int(m.group(2))
    if s.isdigit():
        return "E", int(s)
    if len(s) > 1 and s[0] in "EC" and s[1:].isdigit():
        return s[0], int(s[1:])
    raise ValueError(f"不认识上下文指针：{ref!r}")


def search_terms(query: str) -> list[str]:
    out: list[str] = []
    for match in _TERM_RE.finditer(query or ""):
        term = match.group(0).lower()
        if term not in out:
            out.append(term)
    return out


def _score(text: str, terms: list[str]) -> int:
    low = text.lower()
    total = 0
    for term in terms:
        count = low.count(term)
        if count == 0:
            return 0
        total += count
    return total


def _snippet(text: str, terms: list[str], width: int = 120) -> str:
    low = text.lower()
    spots = [low.find(term) for term in terms]
    spots = [pos for pos in spots if pos >= 0]
    if not spots:
        return " ".join(text[:width].split())
    pos = min(spots)
    start = max(0, pos - 40)
    end = min(len(text), pos + width)
    body = " ".join(text[start:end].split())
    return ("…" if start > 0 else "") + body + ("…" if end < len(text) else "")


class ContextArchive:
    """只追加的原文 + 指针（E=条目，C=compartment）。

    所有回收/压缩都只改渲染；原文永远留在库里，按 id 可精确取回。
    """

    def __init__(self, *, protected_tokens: int = DEFAULT_PROTECTED_TOKENS):
        self.protected_tokens = max(0, int(protected_tokens))
        self._entries: dict[int, ContextEntry] = {}
        self._compartments: dict[int, Compartment] = {}
        self._pending_reclaim: set[int] = set()
        self._next_entry = 1
        self._next_compartment = 1

    # ---- entries ---------------------------------------------------------
    def add(self, kind: str, raw: str, *, importance: int = 0, key: str = "") -> int:
        if not isinstance(raw, str):
            raise TypeError("raw 必须是 str")
        eid = self._next_entry
        self._next_entry += 1
        self._entries[eid] = ContextEntry(
            id=eid, kind=kind, raw=raw, tokens=estimate_tokens(raw),
            importance=int(importance), key=str(key))
        return eid

    def pointer(self, eid: int) -> str:
        return f"§E{eid}§"

    @staticmethod
    def compartment_pointer(cid: int) -> str:
        return f"§C{cid}§"

    def entry(self, eid: int) -> ContextEntry:
        return self._entries[eid]

    def entries(self) -> list[ContextEntry]:
        return [self._entries[k] for k in sorted(self._entries)]

    def expand(self, ref) -> str:
        """精确返回一个条目的原文；C 返回它覆盖的条目的原始 transcript。"""
        kind, ident = _parse_ref(ref)
        if kind == "E":
            return self._entries[ident].raw
        return self._expand_compartment(ident)

    def _expand_compartment(self, cid: int) -> str:
        comp = self._compartments[cid]
        parts = [f"§E{eid}§ {self._entries[eid].kind}\n{self._entries[eid].raw}"
                 for eid in comp.covered]
        return "\n\n".join(parts)

    def add_observation(self, src: str, *, importance: int = 0,
                        key: str = "") -> ObservationLevels:
        eid = self.add("observation", src, importance=importance, key=key)
        return observation_levels(self.pointer(eid), src)

    def pin(self, refs) -> list[int]:
        """把条目标成「重要，不回收」。已经 dropped 的条目也可以 pin（保留权利仍生效）。"""
        ids = []
        for ref in refs:
            kind, eid = _parse_ref(ref)
            if kind != "E":
                raise ValueError("pin 只接受条目指针（§E<n>§）")
            self._entries[eid].pinned = True
            ids.append(eid)
        return ids

    def resolve_entry(self, ref) -> int:
        """指针/整数 → 条目 id；只接受条目指针。"""
        kind, eid = _parse_ref(ref)
        if kind != "E":
            raise ValueError(f"不是条目指针：{ref!r}")
        if eid not in self._entries:
            raise KeyError(eid)
        return eid

    def boost(self, refs, delta: int) -> None:
        """按外部信号（claim/审计）调整重要度；不改变原文。"""
        for ref in refs:
            kind, eid = _parse_ref(ref)
            if kind != "E":
                raise ValueError("boost 只接受条目指针（§E<n>§）")
            self._entries[eid].importance += int(delta)

    def apply_signals(self, signals: RetentionSignals) -> None:
        """把保留信号应用到当前条目；只改 pin/importance/state，不改原文。"""
        if signals.protect_tokens is not None:
            self.protected_tokens = max(0, int(signals.protect_tokens))
        for entry in self.entries():
            if entry.state != "live" or not entry.key:
                continue
            if entry.key in signals.pin:
                self.pin([entry.id])
            delta = signals.boost.get(entry.key)
            if delta:
                self.boost([entry.id], delta)
            if any(term in entry.key for term in signals.cut_terms):
                self.boost([entry.id], -10)
        if signals.dedupe:
            self.drop_duplicates()

    def select_window(self, ids, *, budget_tokens: int,
                      force_ids=(), protected_count: int = 1) -> EntrySelection:
        """在 token 预算内选择条目。

        pinned 与 force 条目一定保留；保护窗口内的条目也保留；其余按
        importance 高优先、同重要度新的优先。放不下进 omitted。
        """
        force = {self.resolve_entry(ref) for ref in force_ids}
        picked: list[ContextEntry] = []
        seen: set[int] = set()
        for ref in ids:
            eid = self.resolve_entry(ref)
            if eid in seen:
                continue
            seen.add(eid)
            e = self._entries[eid]
            if e.state == "live" or e.id in force:
                picked.append(e)
        if not picked:
            return EntrySelection((), (), ())
        included = {e.id for e in picked if e.pinned or e.id in force}
        used = sum(e.tokens for e in picked if e.id in included)
        protected: set[int] = set()
        used_protected = 0
        rest = sorted((e for e in picked if not e.pinned and e.id not in force),
                      key=lambda e: e.id, reverse=True)
        protected_count = max(1, int(protected_count))
        for i, entry in enumerate(rest):
            if i >= protected_count and used_protected + entry.tokens > self.protected_tokens:
                break
            protected.add(entry.id)
            used_protected += entry.tokens
        included |= protected
        used += used_protected
        for entry in sorted((e for e in rest if e.id not in protected),
                             key=lambda e: (e.importance, e.id), reverse=True):
            if used + entry.tokens <= max(0, budget_tokens):
                included.add(entry.id)
                used += entry.tokens
        included_ids = tuple(sorted(included))
        omitted = tuple(sorted(e.id for e in picked if e.id not in included))
        return EntrySelection(included_ids, omitted, tuple(sorted(protected)))

    # ---- protection and reclaim -----------------------------------------
    def protected_ids(self, budget_tokens: int | None = None,
                      min_count: int = 1) -> set[int]:
        """最近 window 的条目（按 token 累计）；至少保护最新 min_count 条。

        默认 min_count=1 与旧行为一致：最新一条无论多大都受保护。
        """
        budget = self.protected_tokens if budget_tokens is None else max(0, int(budget_tokens))
        min_count = max(1, int(min_count))
        out: set[int] = {e.id for e in self._entries.values() if e.pinned}
        live = sorted((e for e in self._entries.values()
                       if e.state == "live" and not e.pinned),
                      key=lambda e: e.id, reverse=True)
        used = 0
        for i, entry in enumerate(live):
            if used + entry.tokens > budget and i >= min_count:
                break
            out.add(entry.id)
            used += entry.tokens
        return out

    @property
    def pending_reclaim(self) -> tuple[int, ...]:
        return tuple(sorted(self._pending_reclaim))

    def replace_reclaim_queue(self, refs) -> tuple[int, ...]:
        """整队替换为当前待回收集合；只留下 live 的条目。"""
        ids: set[int] = set()
        for ref in refs:
            eid = self.resolve_entry(ref)
            if self._entries[eid].state == "live":
                ids.add(eid)
        self._pending_reclaim = ids
        return tuple(sorted(ids))

    def land_reclaim(self, *, protected_count: int = 1) -> list[int]:
        """在允许的回收带里真正 drop 队列；保护窗口内/已固定条目留在队列外。

        返回本轮 dropped 的 id。保护窗口内仍 live 的条目留在队列里，等
        保护窗口移开再处理；pinned/已非 live 的条目从队列移除。
        """
        ids = set(self._pending_reclaim)
        if not ids:
            return []
        dropped = self.drop(ids, protect=True, protected_count=protected_count)
        for eid in ids:
            e = self._entries.get(eid)
            if e is None or e.state != "live" or e.pinned:
                self._pending_reclaim.discard(eid)
        return dropped

    def drop(self, refs, *, protect: bool = True,
             protected_count: int = 1) -> list[int]:
        """标记为 dropped（只改状态，原文仍在）。保护窗口内的不动。

        未知 id 直接报错；已经 dropped/compacted 的跳过。
        """
        ids = [_parse_ref(r)[1] if _parse_ref(r)[0] == "E" else None for r in refs]
        if any(i is None for i in ids):
            raise ValueError("drop 只接受条目指针（§E<n>§）")
        protected = self.protected_ids(min_count=protected_count) if protect else set()
        dropped: list[int] = []
        for eid in ids:
            if eid not in self._entries:
                raise KeyError(eid)
            e = self._entries[eid]
            if e.state != "live" or eid in protected:
                continue
            e.state = "dropped"
            self._pending_reclaim.discard(eid)
            dropped.append(eid)
        return dropped

    def drop_duplicates(self) -> list[int]:
        """同样原文的 live 条目只保留一个（pin 优先）；返回被 dropped 的 id。

        保护窗口不阻止去重：内容完全相同的另一份还在，原文没有丢。
        """
        groups: dict[str, list[ContextEntry]] = {}
        for entry in self._entries.values():
            if entry.state == "live":
                groups.setdefault(entry.raw, []).append(entry)
        dropped: list[int] = []
        for entries in groups.values():
            if len(entries) < 2:
                continue
            # 保留优先级：pinned > importance > 新 id
            keep = max(entries, key=lambda e: (e.pinned, e.importance, e.id))
            for entry in entries:
                if entry.id == keep.id or entry.pinned:
                    continue
                entry.state = "dropped"
                self._pending_reclaim.discard(entry.id)
                dropped.append(entry.id)
        return dropped

    # ---- compartments ----------------------------------------------------
    def compact(self, covered, *, tiers: dict[str, str], importance: int = 50,
                created: int = 0,
                facts: tuple[tuple[str, str], ...] | list[tuple[str, str]] = (),
                events: tuple[str, ...] | list[str] = ()) -> int:
        ids = tuple(dict.fromkeys(covered))
        if not ids:
            raise ValueError("compartment 至少要覆盖一个条目")
        for eid in ids:
            if eid not in self._entries:
                raise KeyError(eid)
        for t in TIERS:
            if not isinstance(tiers.get(t), str) or not tiers[t].strip():
                raise ValueError(f"compartment 缺 {t} 摘要")
        cid = self._next_compartment
        self._next_compartment += 1
        self._compartments[cid] = Compartment(
            id=cid, covered=ids, tiers=dict(tiers),
            importance=int(importance), created=int(created),
            facts=tuple((str(k), str(v)) for k, v in facts),
            events=tuple(str(x) for x in events))
        for eid in ids:
            self._entries[eid].state = "compacted"
            self._pending_reclaim.discard(eid)
        return cid

    def compartments(self) -> list[Compartment]:
        return [self._compartments[k] for k in sorted(self._compartments)]

    def search(self, query: str, *, limit: int = 8,
               budget_tokens: int = 2000) -> SearchResult:
        """短词/关键词检索（不向量、不依赖宿主 FTS）；结果只给 snippet 指针。"""
        terms = search_terms(query)
        if not terms:
            raise ValueError("search query 至少要有可检索词")
        raw: list[tuple[int, str, str, str]] = []
        for entry in self.entries():
            hay = f"{entry.key}\n{entry.kind}\n{entry.raw}"
            score = _score(hay, terms)
            if score:
                raw.append((score, self.pointer(entry.id), "entry",
                            _snippet(hay, terms)))
        for comp in self.compartments():
            keys = " ".join(self._entries[eid].key for eid in comp.covered)
            hay = "\n".join(list(comp.tiers.values()) + [keys,
                *[f"{k} {v}" for k, v in comp.facts], *comp.events])
            score = _score(hay, terms)
            if score:
                raw.append((score, self.compartment_pointer(comp.id), "compartment",
                            _snippet(hay, terms)))
        raw.sort(key=lambda item: (-item[0], item[1]))
        chosen = raw[:max(0, int(limit))]
        hits: list[SearchHit] = []
        omitted: list[str] = []
        used = 0
        for score, pointer, kind, snippet in chosen:
            cost = estimate_tokens(f"{pointer} {kind} {snippet}")
            if used + cost <= max(0, int(budget_tokens)):
                hits.append(SearchHit(pointer, kind, score, snippet))
                used += cost
            else:
                omitted.append(pointer)
        return SearchResult(query, tuple(hits), tuple(omitted), len(raw))

    # ---- serialization ---------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "schema_version": SCHEMA_VERSION,
            "protected_tokens": self.protected_tokens,
            "entries": [{
                "id": e.id, "kind": e.kind, "raw": e.raw,
                "importance": e.importance, "state": e.state,
                "key": e.key, "pinned": e.pinned,
            } for e in self.entries()],
            "compartments": [{
                "id": c.id, "covered": list(c.covered), "tiers": dict(c.tiers),
                "importance": c.importance, "created": c.created,
                "facts": [[k, v] for k, v in c.facts],
                "events": list(c.events),
            } for c in self.compartments()],
            "pending_reclaim": sorted(self._pending_reclaim),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ContextArchive":
        version = data.get("schema_version")
        if version != SCHEMA_VERSION:
            raise ValueError(
                f"不支持的 context schema_version={version!r}（当前 {SCHEMA_VERSION}）")
        out = cls(protected_tokens=int(data.get("protected_tokens", DEFAULT_PROTECTED_TOKENS)))
        for row in data.get("entries", []):
            eid = int(row["id"])
            raw = str(row["raw"])
            out._entries[eid] = ContextEntry(
                id=eid, kind=str(row.get("kind", "")), raw=raw,
                tokens=estimate_tokens(raw),
                importance=int(row.get("importance", 0)),
                state=str(row.get("state", "live")),
                key=str(row.get("key", "")),
                pinned=bool(row.get("pinned", False)))
            out._next_entry = max(out._next_entry, eid + 1)
        for row in data.get("compartments", []):
            cid = int(row["id"])
            out._compartments[cid] = Compartment(
                id=cid, covered=tuple(int(x) for x in row["covered"]),
                tiers={str(k): str(v) for k, v in row["tiers"].items()},
                importance=int(row.get("importance", 50)),
                created=int(row.get("created", 0)),
                facts=tuple((str(k), str(v)) for k, v in row.get("facts", [])),
                events=tuple(str(x) for x in row.get("events", [])))
            out._next_compartment = max(out._next_compartment, cid + 1)
        for eid in data.get("pending_reclaim", []):
            eid = int(eid)
            if eid in out._entries and out._entries[eid].state == "live":
                out._pending_reclaim.add(eid)
        return out

    def save(self, path: str | pathlib.Path) -> None:
        """原子写盘；崩溃最多留下旧文件，不会留下半截 JSON。"""
        p = pathlib.Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8")
        os.replace(tmp, p)

    @classmethod
    def load(cls, path: str | pathlib.Path) -> "ContextArchive":
        """读回并严格校验；损坏/未知 schema 直接 fail-loud。"""
        p = pathlib.Path(path)
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"context 档案读取失败：{p}（{type(exc).__name__}）") from exc
        if not isinstance(data, dict):
            raise ValueError(f"context 档案顶层不是对象：{p}")
        return cls.from_dict(data)


# ---- baseline rendering (ported from magic-context compartments) ----------

def select_tier(importance: int, age_ms: int) -> str:
    """参考实现的分档：按年龄四档，importance 高/低一档。"""
    ages = (10 * 60_000, 2 * 60 * 60_000, 24 * 60 * 60_000)
    idx = 0 if age_ms < ages[0] else 1 if age_ms < ages[1] else 2 if age_ms < ages[2] else 3
    if importance >= 80:
        idx -= 1
    elif importance <= 20:
        idx += 1
    return TIERS[max(0, min(len(TIERS) - 1, idx))]


def render_compartment(comp: Compartment, now: int = 0,
                       *, force_tier: str | None = None) -> str:
    tier = force_tier or select_tier(comp.importance, max(0, now - comp.created))
    minutes = max(0, round((now - comp.created) / 60_000))
    lines = [f"§C{comp.id}§ [{tier}, importance {comp.importance}, {minutes}m ago]",
             comp.tiers[tier]]
    if comp.facts:
        lines.append("facts: " + " | ".join(
            f"[{k}] {v}" if k else v for k, v in comp.facts))
    if comp.events:
        lines.append("events: " + " | ".join(comp.events))
    return "\n".join(lines)


@dataclass(frozen=True)
class BaselineRender:
    text: str
    included: tuple[int, ...]
    omitted: tuple[int, ...]


def render_baseline(compartments, *, budget_tokens: int, now: int = 0) -> BaselineRender:
    """按预算渲染 baseline。

    选择：important 高优先、同重要度新的优先；某个放不下先降 p4，再放不下
    就进 omitted。渲染：放得下的按 created 时间顺序。**不静默省略。**
    """
    comps = list(compartments)
    if not comps:
        return BaselineRender("", (), ())
    priority = sorted(comps, key=lambda c: (c.importance, c.created, c.id), reverse=True)
    picked: dict[int, str] = {}
    used = 0
    omitted: list[int] = []
    for comp in priority:
        full = render_compartment(comp, now)
        full_cost = estimate_tokens(full)
        if used + full_cost <= budget_tokens:
            picked[comp.id] = full
            used += full_cost
            continue
        small = render_compartment(comp, now, force_tier="p4")
        small_cost = estimate_tokens(small)
        if used + small_cost <= budget_tokens:
            picked[comp.id] = small
            used += small_cost
        else:
            omitted.append(comp.id)
    by_id = {c.id: c for c in comps}
    included = sorted(picked, key=lambda cid: (by_id[cid].created, cid))
    text = "\n\n".join(picked[cid] for cid in included)
    if omitted:
        omitted.sort(key=lambda cid: (by_id[cid].created, cid))
        marker = "[omitted compartments: " + " ".join(
            f"§C{cid}§" for cid in omitted) + "]"
        text = (text + "\n\n" if text else "") + marker
    return BaselineRender(text, tuple(included), tuple(omitted))
