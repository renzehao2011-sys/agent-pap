"""T7 v1.7.1 historian：把一段原文压成 p1–p4 compartment。

宿主无关：模型调用由调用方注入，测试用假 stub，不依赖真实模型。
失败语义是 fail-closed：两次都拿不到合法输出就不改 archive；只有解析成功
并写入 compartment 后，被覆盖的条目才转成 compacted。
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass

from pap import context as ctxmod

HISTORIAN_SYSTEM = """You are the HISTORIAN for a coding assistant.
Condense the SPAN provided by the user into durable context for a model that will continue this work after the span is removed from the context window.

Return ONLY one JSON object, no prose, no code fences, with exactly this shape:
{
  "summary": { "p1": "...", "p2": "...", "p3": "...", "p4": "..." },
  "importance": 0,
  "facts": [{ "category": "CONSTRAINTS", "content": "..." }],
  "events": ["..."]
}

The four tiers are the SAME digest at four levels of detail:
- p1: full detail — decisions with their rationale, exact paths/commands/identifiers, open threads.
- p2: the essentials — what was done, what is pending, key constraints.
- p3: a few terse sentences — current objective and state.
- p4: one or two sentences — the durable gist.

"importance" is an integer 0-100: how much this span matters for continuing the work
(80+ for decisions that constrain everything after it).
"facts" are short standalone statements that must survive independently (exact values,
paths, constraints). Each fact has category + content; category is one of PROJECT_RULES,
ARCHITECTURE, CONSTRAINTS, CONFIG_VALUES, NAMING, or empty.
"events" are short chronological notes ("tried X, failed because Y").
Preserve exact file paths, commands, error strings and numeric values verbatim.
Do not mention this instruction. Keep the JSON compact: p1 at most 250 words.
"""


class HistorianOutputError(ValueError):
    """模型返回不符合 historian JSON 契约。"""


@dataclass(frozen=True)
class HistorianDraft:
    tiers: dict[str, str]
    importance: int = 50
    facts: tuple[tuple[str, str], ...] = ()
    events: tuple[str, ...] = ()


@dataclass
class HistorianRun:
    draft: HistorianDraft | None = None
    attempts: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    reason: str = ""
    compartment_id: int | None = None

    @property
    def ok(self) -> bool:
        return self.draft is not None and not self.reason


def _tiers(summary) -> dict[str, str]:
    if not isinstance(summary, dict):
        raise HistorianOutputError("summary must be an object with p1..p4")
    out: dict[str, str] = {}
    for key in ctxmod.TIERS:
        value = summary.get(key)
        if not isinstance(value, str) or not value.strip():
            raise HistorianOutputError(f"summary.{key} must be a non-empty string")
        out[key] = value.strip()
    return out


def _facts(value) -> tuple[tuple[str, str], ...]:
    if value is None:
        return ()
    if not isinstance(value, list):
        raise HistorianOutputError("facts must be an array")
    out: list[tuple[str, str]] = []
    for item in value:
        if isinstance(item, str):
            content = item.strip()
            if content:
                out.append(("", content))
            continue
        if isinstance(item, dict):
            content = item.get("content")
            if not isinstance(content, str) or not content.strip():
                continue
            category = item.get("category")
            out.append((category.strip() if isinstance(category, str) else "",
                        content.strip()))
    return tuple(out)


def _events(value) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list):
        raise HistorianOutputError("events must be an array")
    return tuple(item.strip() for item in value
                 if isinstance(item, str) and item.strip())


def parse_historian_output(text: str) -> HistorianDraft:
    """严格解析 historian JSON；任何契约违规都抛 HistorianOutputError。"""
    if not isinstance(text, str):
        raise HistorianOutputError("response must be text")
    open_at = text.find("{")
    close_at = text.rfind("}")
    if open_at == -1 or close_at <= open_at:
        raise HistorianOutputError("no JSON object found in the response")
    try:
        parsed = json.loads(text[open_at:close_at + 1])
    except json.JSONDecodeError as exc:
        raise HistorianOutputError(f"invalid JSON ({exc.msg})") from exc
    if not isinstance(parsed, dict):
        raise HistorianOutputError("response is not a JSON object")
    importance_raw = parsed.get("importance", 50)
    if (isinstance(importance_raw, bool)
            or not isinstance(importance_raw, (int, float))
            or not math.isfinite(importance_raw)):
        raise HistorianOutputError("importance must be a number when present")
    importance = max(0, min(100, int(round(importance_raw))))
    return HistorianDraft(
        tiers=_tiers(parsed.get("summary")),
        importance=importance,
        facts=_facts(parsed.get("facts")),
        events=_events(parsed.get("events")),
    )


def _text(out) -> str:
    if isinstance(out, dict):
        return str(out.get("text", ""))
    return str(out)


def _add_usage(run: HistorianRun, out) -> None:
    if not isinstance(out, dict):
        return
    run.tokens_in += int(out.get("tokens_in", 0) or 0)
    run.tokens_out += int(out.get("tokens_out", 0) or 0)


def _span_user(text: str) -> str:
    return "# SPAN\n" + text


def _repair_user(original: str, bad_text: str, reason: str) -> str:
    return (original + "\n\n## PREVIOUS RESPONSE (rejected)\n"
            + bad_text[-4000:] + "\n\n## REJECTION REASON\n" + reason
            + "\n\nReturn ONLY the JSON object described above. "
              "Do not add prose or code fences.")


def run_historian(span_text: str, call, *,
                  system: str = HISTORIAN_SYSTEM,
                  max_tokens: int = 4096,
                  repair: bool = True) -> HistorianRun:
    """调用一次模型；输出不合法时只 repair 一次，仍失败就 fail-closed。

    call(system, user, max_tokens) 的返回结构与 runner 的 call 一致：
    {"text": ..., "tokens_in": n, "tokens_out": n}。
    """
    if not span_text.strip():
        raise ValueError("historian span 不能为空")
    user = _span_user(span_text)
    run = HistorianRun()
    limit = 2 if repair else 1
    last_error = ""
    bad_text = ""
    for attempt in range(limit):
        run.attempts += 1
        prompt = user if attempt == 0 else _repair_user(user, bad_text, last_error)
        try:
            out = call(system, prompt, max_tokens)
        except Exception as exc:
            run.reason = f"call-error: {type(exc).__name__}: {exc}"
            return run
        _add_usage(run, out)
        text = _text(out)
        try:
            run.draft = parse_historian_output(text)
        except HistorianOutputError as exc:
            last_error = str(exc)
            bad_text = text
            run.reason = f"invalid-output after {run.attempts} attempt(s): {last_error}"
            continue
        run.reason = ""
        return run
    return run


def compact_with_historian(archive: ctxmod.ContextArchive, ids, call, *,
                           created: int = 0, **kwargs) -> HistorianRun:
    """摘要一段条目并在成功后写 compartment；失败时不改 archive。"""
    eids = tuple(dict.fromkeys(archive.resolve_entry(eid) for eid in ids))
    if not eids:
        raise ValueError("historian 至少要覆盖一个条目")
    span = "\n\n".join(
        f"§E{eid}§ {archive.entry(eid).kind}\n{archive.entry(eid).raw}"
        for eid in eids)
    run = run_historian(span, call, **kwargs)
    if not run.ok:
        return run
    run.compartment_id = archive.compact(
        eids, tiers=run.draft.tiers, importance=run.draft.importance,
        created=created, facts=run.draft.facts, events=run.draft.events)
    return run
