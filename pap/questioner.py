"""T9 v3 planner/questioner：从任务与仓库提出结构化歧义问题。

这里只生成候选问题；问题契约校验和落盘仍由 `clarify` 负责。
没有模型调用时由调用方注入 `call(system, user, max_tokens)`；测试不联网。
"""
from __future__ import annotations

import json
import pathlib

from pap import clarify as Q
from pap import code_anchors
from pap import compiler, llm

MAX_FILES = 6
MAX_FILE_CHARS = 1800
MAX_CONTEXT_CHARS = 6000

QUESTIONER_SYSTEM = (
    "你是 agent-pap 的需求澄清 questioner。\n"
    "只问会改变本次实现或验证方案、且仓库本身无法决定的问题。\n"
    "不要猜需求，不要问开放问题，不要重复仓库或 REQUIREMENTS.md 已能确定的事。\n"
    "问题数量不设全局上限；每轮尽量把下一个验收节点需要的信息问全，但每个问题必须有 field（对应 IR 字段）、question、options、"
    "default、impact；default 必须是 options 之一。\n"
    "不要输出 id；编号由 clarify 按现有 REQUIREMENTS 统一分配。\n"
    "不要自己添加「其他/直接说」选项，clarify 会自动补自由文本兜底。\n"
    "没有真正歧义就返回 {\"ambiguity\":[]}。\n"
    "只返回一个合法 JSON 对象：{\"ambiguity\":[{\"field\":\"...\","
    "\"question\":\"...\",\"options\":[\"...\"],\"default\":\"...\","
    "\"impact\":\"...\"}]}。不要输出解释、Markdown、代码围栏或尾随文字；"
    "不要尾随逗号；JSON 字符串里的双引号必须转义；如果无法提出问题时返回 "
    "{\"ambiguity\":[]}，不要返回空文本。"
)


class QuestionerOutputError(ValueError):
    """模型输出不符合 questioner 契约。"""


def _json_object(text: str) -> dict:
    if not isinstance(text, str):
        raise QuestionerOutputError("questioner response must be text")
    open_at = text.find("{")
    close_at = text.rfind("}")
    if open_at == -1 or close_at <= open_at:
        raise QuestionerOutputError("no JSON object found in questioner response")
    try:
        parsed = json.loads(text[open_at:close_at + 1])
    except json.JSONDecodeError as exc:
        raise QuestionerOutputError(f"invalid questioner JSON: {exc.msg}") from exc
    if not isinstance(parsed, dict):
        raise QuestionerOutputError("questioner response is not a JSON object")
    return parsed


def parse_questioner_output(text: str) -> list[dict]:
    """严格解析并校验 questioner JSON；不生成真正落盘的 ID。"""
    parsed = _json_object(text)
    raw = parsed.get("ambiguity")
    if not isinstance(raw, list):
        raise QuestionerOutputError("questioner JSON must contain an ambiguity array")
    cleaned = [
        {key: value for key, value in item.items() if key != "id"}
        if isinstance(item, dict) else item
        for item in raw
    ]
    try:
        Q.parse_questions(cleaned)
    except ValueError as exc:
        raise QuestionerOutputError(str(exc)) from exc
    return [dict(item) for item in cleaned if isinstance(item, dict)]


def _resolve_paths(task: str, root: pathlib.Path,
                   paths: list[str] | None) -> list[str]:
    if paths is not None:
        return [p for p in paths if (root / p).is_file()][:MAX_FILES]
    scope = compiler.compile_intent(task).get("scope", {}).get("paths", [])
    found = [p for p in scope if (root / p).is_file()]
    if not found:
        candidates = sorted((root / "src").glob("*.py")) if (root / "src").is_dir() \
            else sorted(root.glob("*.py"))
        found = [str(p.relative_to(root)) for p in candidates]
    return found[:MAX_FILES]


def _file_block(root: pathlib.Path, rel: str) -> str:
    path = root / rel
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
    if path.suffix == ".py":
        try:
            summary = code_anchors.summary(text)
            anchors = code_anchors.anchors(text)
        except SyntaxError:
            summary = f"{len(text.splitlines())} 行（无法解析）"
            anchors = text[:MAX_FILE_CHARS]
    else:
        summary = f"{len(text.splitlines())} 行"
        anchors = text[:MAX_FILE_CHARS]
    return (
        f"## {rel}\n"
        f"摘要: {summary}\n"
        f"锚点:\n{anchors[:MAX_FILE_CHARS]}"
    )


def build_questioner_prompt(task: str, root: str | pathlib.Path, *,
                            paths: list[str] | None = None,
                            plan: str = "",
                            gaps: list[str] | None = None) -> str:
    root = pathlib.Path(root)
    chosen = _resolve_paths(task, root, paths)
    blocks: list[str] = []
    total = 0
    for rel in chosen:
        block = _file_block(root, rel)
        if not block:
            continue
        if total + len(block) > MAX_CONTEXT_CHARS:
            break
        blocks.append(block)
        total += len(block)
    existing = ""
    req = root / "REQUIREMENTS.md"
    if req.is_file():
        try:
            existing = req.read_text(encoding="utf-8")[:1500]
        except (OSError, UnicodeDecodeError):
            existing = ""
    context = "\n\n".join(blocks) or "（没有可读源码）"
    plan_block = f"# 当前待做/下一个验收节点\n{plan.strip() or '（未提供）'}\n\n"
    gap_block = ""
    if gaps:
        gap_block = "# 已知待补缺口\n" + "\n".join(
            f"- {str(gap)}" for gap in gaps) + "\n\n"
    return (
        f"# 任务\n{task}\n\n"
        f"# 仓库锚点\n{context}\n\n"
        f"# 已有 REQUIREMENTS\n{existing or '（无）'}\n\n"
        f"{plan_block}{gap_block}"
        "只提出真正影响本次改动/验证的问题。只输出一个合法 JSON 对象，"
        "不要代码块、解释或尾随文字。"
    )


def propose_ambiguity(task: str, root: str | pathlib.Path, *,
                      call=None, model: str | None = None,
                      paths: list[str] | None = None,
                      plan: str = "", gaps: list[str] | None = None,
                      max_tokens: int = 600) -> list[dict]:
    """调用模型生成候选 `ambiguity`；默认模型为 compiler 档。"""
    if call is None:
        model = model or compiler.COMPILER_MODEL

        def call(system, user, budget):
            return llm.call(model, str(system).encode("utf-8"), user, budget)
    user = build_questioner_prompt(task, root, paths=paths, plan=plan, gaps=gaps)
    out = call(QUESTIONER_SYSTEM, user, max_tokens)
    text = out.get("text", "") if isinstance(out, dict) else str(out)
    return parse_questioner_output(text)
