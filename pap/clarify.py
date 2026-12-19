"""T9 v2.0 需求澄清状态机（无模型依赖）。

IR.ambiguity 是已经结构化的问题列表；本模块只负责：
- 校验（字段、选项、默认值 + 自由文本兜底；问题数量可按轮限制，不设全局上限）；
- 写 REQUIREMENTS.md（A<n> 段，回答/来源）；
- 用注入的 answerer 收答案，或无人值守时写 ASSUME / ASK_QUEUE.md；
- answer 证据绑 REQUIREMENTS.md#A<n>，已 BACKED 的问题不再问；
- need: [A1,A3] 必须都有回答，否则不允许进入 runner。

它不生成问题——问题生成留给 planner/questioner；v2.0 先保证契约和状态机。
"""
from __future__ import annotations

import copy
import json
import pathlib
import re
from dataclasses import dataclass, field

from pap import claims as C
from pap import requirements as R

OTHER = "都不对，我直接说"
VAGUE = {"随便", "都可以", "你定", "不知道", "都行"}
_ANCHOR = re.compile(r"^A\d+$")


@dataclass(frozen=True)
class Question:
    id: str
    field: str
    question: str
    options: tuple[str, ...]
    default: str
    impact: str = ""


@dataclass
class ClarifyResult:
    ok: bool
    ir: dict
    asked: list[str] = field(default_factory=list)
    reused: list[str] = field(default_factory=list)
    assumed: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    reason: str = ""
    requirements_text: str = ""


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def parse_questions(raw, existing_text: str = "",
                    max_questions: int | None = None) -> list[Question]:
    """把 IR.ambiguity 规范成 Question；不合契约直接抛 ValueError。"""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("ambiguity 必须是列表")
    if max_questions is not None and len(raw) > int(max_questions):
        raise ValueError(f"本轮最多 {int(max_questions)} 个问题，实际 {len(raw)}")
    used = set(R.anchors(existing_text))
    batch: set[str] = set()
    out: list[Question] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("ambiguity 的每一项必须是对象")
        qid = _text(item.get("id"))
        if not qid:
            n = 1
            while f"A{n}" in used:
                n += 1
            qid = f"A{n}"
        if not _ANCHOR.fullmatch(qid):
            raise ValueError(f"问题 id 必须是 A<n>：{qid!r}")
        if qid in batch:
            raise ValueError(f"问题 id 重复：{qid}")
        field_name = _text(item.get("field"))
        question = _text(item.get("question"))
        if not field_name:
            raise ValueError(f"{qid} 缺 field（问题会影响哪个 IR 字段）")
        if not question:
            raise ValueError(f"{qid} 缺 question")
        opts_raw = item.get("options")
        if not isinstance(opts_raw, list):
            raise ValueError(f"{qid} 的 options 必须是列表")
        options = []
        for opt in opts_raw:
            value = _text(opt)
            if value and value not in options:
                options.append(value)
        if OTHER not in options:
            options.append(OTHER)
        if not options or len(options) == 1 and options[0] == OTHER:
            raise ValueError(f"{qid} 必须至少有一个可判定选项")
        default = _text(item.get("default"))
        if not default:
            raise ValueError(f"{qid} 缺 default（无人值守时要用）")
        if default == OTHER or default not in options:
            raise ValueError(f"{qid} 的 default 必须是显式选项：{default!r}")
        out.append(Question(qid, field_name, question, tuple(options),
                            default, _text(item.get("impact"))))
        used.add(qid)
        batch.add(qid)
    return out


def _valid_answer(q: Question, answer: str) -> bool:
    answer = answer.strip()
    if not answer or answer == OTHER:
        return False
    if answer in VAGUE and answer not in q.options:
        return False
    return True


def _answer_claim(conn, root: pathlib.Path, anchor: str):
    """返回 (claim_id, backed)。只认 files 中出现 REQUIREMENTS.md#anchor 的 answer claim。"""
    rows = conn.execute(
        "SELECT id, files FROM claims WHERE kind='answer' ORDER BY id DESC").fetchall()
    for row in rows:
        try:
            files = json.loads(row["files"] or "[]")
        except (TypeError, json.JSONDecodeError):
            continue
        if f"REQUIREMENTS.md#{anchor}" not in files:
            continue
        return row["id"], C.verify(conn, row["id"], root) == C.BACKED
    return None, False


def _append_ask_queue(path: pathlib.Path, q: Question, answer: str) -> None:
    text = path.read_text(encoding="utf-8") if path.exists() else "# ASK QUEUE\n"
    if R.section(text, q.id) is not None:
        return
    if not text.endswith("\n"):
        text += "\n"
    text += (
        f"\n## {q.id}\n"
        f"- 问题：{q.question}\n"
        f"- 默认：{answer}\n"
        f"- 来源：ASSUME\n"
        f"- 影响：{q.impact}\n"
    )
    path.write_text(text, encoding="utf-8")


def _record_answer(conn, root: pathlib.Path, q: Question, answer: str,
                   source: str) -> None:
    C.append(conn, f"{q.id}：{q.question} -> {answer}（来源：{source}）", kind="answer",
             ev=C.Evidence("answer", [f"REQUIREMENTS.md#{q.id}"], node=q.id),
             root=root)


def clarify(ir: dict, root: str | pathlib.Path, conn, *,
            answerer=None, allow_assume: bool = False,
            max_questions: int | None = None) -> ClarifyResult:
    """解析 ambiguity、写需求/答案；失败时返回 ok=False（不抛模型/网络错误）。"""
    root = pathlib.Path(root)
    out_ir = copy.deepcopy(ir)
    req_path = root / "REQUIREMENTS.md"
    req_text = req_path.read_text(encoding="utf-8") if req_path.exists() else ""
    raw = out_ir.get("ambiguity") or []
    result = ClarifyResult(ok=True, ir=out_ir)
    try:
        questions = parse_questions(raw, req_text, max_questions=max_questions)
    except ValueError as exc:
        result.ok = False
        result.reason = f"invalid-ambiguity: {exc}"
        result.requirements_text = req_text
        return result

    # 先落 open 段；后面回答才能锚到真实文件。
    for q in questions:
        old = R.fields(req_text, q.id)
        if old is not None:
            same = (old.get("field") == q.field and old.get("question") == q.question
                    and old.get("options") == list(q.options)
                    and old.get("default") == q.default)
            if not same:
                result.ok = False
                result.missing.append(q.id)
                result.reason = f"{q.id} 已存在但问题/选项/默认不同，拒绝覆盖"
                result.requirements_text = req_text
                return result
        req_text = R.add_question(
            req_text, q.id, question=q.question, field=q.field,
            options=list(q.options), default=q.default, impact=q.impact)
    if req_text:
        req_path.write_text(req_text, encoding="utf-8")

    for q in questions:
        cid, backed = _answer_claim(conn, root, q.id)
        data = R.fields(req_text, q.id) or {}
        existing_answer = _text(data.get("answer"))
        if backed and existing_answer:
            result.reused.append(q.id)
            continue
        if cid is None and existing_answer:
            # 手工写入的答案：补 claim，不重复问。
            result.reused.append(q.id)
            _record_answer(conn, root, q, existing_answer,
                           _text(data.get("source")) or "user")
            continue
        source = "user"
        if answerer is not None:
            raw_answer = answerer(q)
            if raw_answer is None and allow_assume:
                answer, source = q.default, "ASSUME"
                result.assumed.append(q.id)
            elif raw_answer is None:
                result.ok = False
                result.missing.append(q.id)
                result.reason = f"未回答：{q.id}"
                break
            else:
                answer = _text(raw_answer)
                if not _valid_answer(q, answer):
                    result.ok = False
                    result.missing.append(q.id)
                    result.reason = f"{q.id} 的答案为空或不具体：{answer!r}"
                    break
                result.asked.append(q.id)
        elif allow_assume:
            answer, source = q.default, "ASSUME"
            result.assumed.append(q.id)
        else:
            result.ok = False
            result.missing.append(q.id)
            result.reason = f"需要回答：{q.id}"
            break
        req_text = R.set_answer(req_text, q.id, answer, source)
        req_path.write_text(req_text, encoding="utf-8")
        _record_answer(conn, root, q, answer, source)
        if source == "ASSUME":
            _append_ask_queue(root / "ASK_QUEUE.md", q, answer)

    # need 检查；任务文本和显式 ir.need 都算。
    need_raw = out_ir.get("need") or []
    if isinstance(need_raw, str):
        need_raw = [need_raw]
    refs = list(need_raw)
    refs += R.need_refs(out_ir.get("task", ""))
    seen: list[str] = []
    for ref in refs:
        if ref not in seen:
            seen.append(ref)
    for ref in seen:
        data = R.fields(req_text, ref)
        if data is None or not _text(data.get("answer")):
            if ref not in result.missing:
                result.missing.append(ref)
            result.ok = False
            if not result.reason:
                result.reason = f"缺需求回答：{ref}"
    if not result.ok:
        result.ir["ambiguity"] = raw
        result.requirements_text = req_text
        return result

    answers = {}
    # 所有 requirements（包括 need 引用但不在本轮提问里的）都带给执行层。
    for anchor in R.anchors(req_text):
        data = R.fields(req_text, anchor)
        if data is None or not _text(data.get("answer")):
            continue
        if anchor in {q.id for q in questions} or anchor in seen:
            answers[anchor] = {
                "field": data.get("field", ""),
                "question": data.get("question", ""),
                "answer": data.get("answer", ""),
                "source": data.get("source", ""),
            }
    result.ir["requirements"] = answers
    result.ir["ambiguity"] = []
    result.ir["need"] = seen
    result.requirements_text = req_text
    return result
