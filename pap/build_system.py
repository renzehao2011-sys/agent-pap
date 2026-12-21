"""build_system() —— 字节级冻结的前缀构造器。

红线 1：同样输入 → 字节相同的输出。
禁止出现 datetime.now() / random / 未排序 dict / 绝对路径 / 用户名 / 环境变量读取。
任何对这些的引入都会被 assert_prefix_safe() 与 test_system_bytes_stable.py 拦下。

system 段 = control_law + slot + envelope 规格 + tools schema。
mandate / ttl / tokens_used 一律不进 system 段（见 build_user / assemble）。
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re

import yaml

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent                      # pap/ 的上一级才是仓库根
PROTOCOL_PATH = ROOT / "protocol" / "v1.yaml"

SLOTS: tuple[str, ...] = ()   # 由 protocol.slots.order 填充（见文件末）

# 惩罚性扫描：这些模式出现在 system 段即代表前缀会被打穿
FORBIDDEN = (
    re.compile(r"\d{4}-\d{2}-\d{2}"),
    re.compile(r"\d{2}:\d{2}:\d{2}"),
    re.compile(r"(?<![0-9a-f])[0-9a-f]{32,}"),  # 随机 uuid/hex id
    re.compile(r"/root/|/home/|/storage/|/Users/|[A-Za-z]:\\\\"),
    re.compile(r"sk-[A-Za-z0-9]"),
    re.compile(r"request_id"),
)

_cache: dict[str, tuple[int, dict]] = {}


def load_protocol(path: pathlib.Path | str | None = None) -> dict:
    """按文件内容缓存；同内容 → 同 dict（排序后的读视图）。"""
    p = pathlib.Path(path) if path else PROTOCOL_PATH
    key = str(p)
    stamp = p.stat().st_mtime_ns
    hit = _cache.get(key)
    if hit and hit[0] == stamp:
        return hit[1]
    with p.open("r", encoding="utf-8") as fh:
        proto = yaml.safe_load(fh)
    _cache[key] = (stamp, proto)
    return proto


def _sorted_json(obj) -> str:
    """锁死字节：sort_keys + 固定分隔符 + 不做 ascii 转义。"""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def render_tools(proto: dict) -> str:
    tools = proto.get("tools", {})
    lines = []
    for name in sorted(tools):  # 显式排序，不依赖插入序
        spec = tools[name]
        args = spec.get("args", {})
        lines.append(f"- {name}: {spec.get('desc_cn', '')} args={_sorted_json(args)}")
    return "\n".join(lines)


# 报告四键是输出侧的可选段，不进 system：system 只描述路由前置那 7 行
# （协议红线 1：system 字节冻结；四键写进去会让每轮都多付，且违反红线）
_REPORT_KEYS = {"scope", "function", "boundary", "cost"}


def render_envelope_spec(proto: dict) -> str:
    env = proto["envelope"]
    fields = " ".join(f"{k}({w})" for k, w in env["meta_fields"]
                      if k not in _REPORT_KEYS)
    tpl = env.get("literal_template", "").rstrip()
    return (
        "输出必须是三区信封，顺序固定：META / DELTA / NOTE。\n"
        "逐字照抄下面模板的行结构：一行一个字段，行首字段名+冒号，不许把多字段合并成一行，不许改顺序。\n"
        f"{tpl}\n"
        f"META 字段与宽度：{fields}\n"
        f"NOTE 硬上限 {env['note_limit']} 字，可为空。\n"
        "DELTA 只发增量与新沉淀口径，形式："
        + "; ".join(env["delta_forms"])
        + "。\n"
        + env.get("action_channel_rule", "")
        + "\n不发聊天记录，不复述历史。"
    )


def render_context_pack(proto: dict) -> str:
    """把变化极慢的资产渲染成 system 段。顺序固定，条目用 protocol 里的原顺序。"""
    cp = proto.get("context_pack") or {}
    blocks = []
    for title, key in (("PROJECT FACTS", "project_facts"), ("CALIBERS", "calibers"),
                       ("ACCEPT GRAMMAR", "accept_grammar"), ("REVIEW TASTE", "review_taste")):
        items = cp.get(key) or []
        if items:
            blocks.append(f"# {title}\n" + "\n".join(f"- {x}" for x in items))
    return "\n".join(blocks)


#: system 段的五个可组合部件，顺序即拼接顺序
SECTIONS: tuple[str, ...] = ("control_law", "slot", "envelope", "tools", "context_pack")

_SECTION_TITLE = {
    "envelope": "# ENVELOPE",
    "tools": "# TOOLS",
    "context_pack": "# CONTEXT PACK",
}


def _default_sections(slot: str, proto: dict) -> list[str]:
    """按 carries_* 判定默认段组合。这条路径必须与历史字节完全一致。"""
    out = ["control_law", "slot"]
    if slot in (proto["slots"].get("carries_envelope") or []):
        out += ["envelope", "tools"]
    if slot in (proto["slots"].get("carries_context") or []):
        out += ["context_pack"]
    return out


def build_system(slot: str = "v_lean", protocol: dict | None = None, *,
                 sections: "tuple[str, ...] | list[str] | None" = None,
                 overrides: dict | None = None) -> bytes:
    """纯函数：入参决定输出字节，别无其它输入。

    默认槽是 v_lean（686B，不带 ENVELOPE/TOOLS）。早期单轮实验（n=3/变体）里
    v_simple 2100B 0/3，去掉 ENVELOPE/TOOLS 的 705B 档 3/3；那批 705B 用的是
    v_simple 的槽体，不是当前 686B v_lean（见 docs/EARLY_OPTIMIZATION_AUDIT.md）。

    参数化（D9，2026-12-06）：槽从「6 个整段配方」升级为「5 个可组合部件」，
    这样才扫得动「控制律多长」「信封要不要」。

    - ``sections=None``（默认）→ 完全沿用 ``carries_*`` 判定，**字节与历史一致**
    - ``sections=("control_law",)`` → 只要控制律
    - ``overrides={"control_law": "..."}`` → 换掉某段正文（用于长度扫描）

    红线 1 不变：默认调用的输出字节一个都不许动。参数化只是**多开一条路**。
    """
    if slot not in SLOTS:
        raise ValueError(f"unknown slot: {slot}")
    proto = protocol or load_protocol()
    ov = overrides or {}

    unknown = set(ov) - set(SECTIONS)
    if unknown:
        raise ValueError(f"unknown section override: {sorted(unknown)}")

    chosen = _default_sections(slot, proto) if sections is None else list(sections)
    bad = set(chosen) - set(SECTIONS)
    if bad:
        raise ValueError(f"unknown section: {sorted(bad)}")

    parts: list[str] = []
    for sec in SECTIONS:                     # 固定顺序，不随 sections 入参顺序变
        if sec not in chosen:
            continue
        if sec == "control_law":
            parts += ["# CONTROL LAW", ov.get("control_law", proto["control_law"]).rstrip()]
        elif sec == "slot":
            body = ov.get("slot", proto["slots"][slot])
            parts += [f"# SYSTEM SLOT: {slot}", body.rstrip()]
        elif sec == "context_pack":
            pack = ov.get("context_pack") or render_context_pack(proto)
            if pack:                          # 空包不加标题，与历史行为一致
                parts += [_SECTION_TITLE[sec], pack]
        else:
            rendered = ov.get(sec)
            if rendered is None:
                rendered = render_envelope_spec(proto) if sec == "envelope" else render_tools(proto)
            parts += [_SECTION_TITLE[sec], rendered]

    text = "\n".join(parts).rstrip() + "\n"
    assert_prefix_safe(text)
    return text.encode("utf-8")


def system_sections(slot: str = "v_lean", protocol: dict | None = None) -> list[dict]:
    """按段拆解 system，回报每段字节数与占比。给参数扫描和调参页面用。

    只读：不改任何默认值，也不缓存。字节数含段标题，与实际拼进 system 的一致。
    """
    proto = protocol or load_protocol()
    chosen = _default_sections(slot, proto)
    total = len(build_system(slot, proto))
    pack = render_context_pack(proto)
    blocks = {
        "control_law": "# CONTROL LAW\n" + proto["control_law"].rstrip(),
        "slot": f"# SYSTEM SLOT: {slot}\n" + proto["slots"][slot].rstrip(),
        "envelope": "# ENVELOPE\n" + render_envelope_spec(proto),
        "tools": "# TOOLS\n" + render_tools(proto),
        "context_pack": ("# CONTEXT PACK\n" + pack) if pack else "",
    }
    rows = []
    for sec in SECTIONS:
        inc = sec in chosen and bool(blocks[sec])
        size = len(blocks[sec].encode("utf-8")) if inc else 0
        rows.append({
            "section": sec,
            "included": inc,
            "bytes": size,
            "share": round(size / total, 4) if total else 0.0,
        })
    return rows


def assert_prefix_safe(text: str) -> None:
    for pat in FORBIDDEN:
        m = pat.search(text)
        if m:
            raise AssertionError(f"prefix poison: {pat.pattern} matched {m.group(0)!r}")


def system_sha(slot: str, protocol: dict | None = None) -> str:
    return hashlib.sha256(build_system(slot, protocol)).hexdigest()


# ── user 段：mandate / ttl / 预算 / delta 都住这里 ─────────────


def build_user(ir: dict, ctx_delta: dict | None = None) -> str:
    """mandate 全块序列化进 user 段。ttl 变化只改这里，system 段一个字节不动。"""
    mandate = ir.get("mandate", {})
    scope = {
        "paths": sorted(mandate.get("scope", {}).get("paths", [])),
        "net": mandate.get("scope", {}).get("net", "deny"),
        "fs": mandate.get("scope", {}).get("fs", "readonly"),
    }
    budget = mandate.get("budget", {})
    accept = ir.get("accept", [])
    head = {
        "intent": ir.get("intent"),
        "mandate_id": mandate.get("id"),
        "issuer": mandate.get("issuer"),
        "scope": scope,
        "budget": {
            "tokens_out": budget.get("tokens_out"),
            "steps": budget.get("steps"),
            "wall_sec": budget.get("wall_sec"),
        },
        "risk": mandate.get("risk"),
        "ttl_sec": mandate.get("ttl_sec"),
        "on_fail": ir.get("on_fail", "abort"),
    }
    lines = ["# TASK"]
    if (ir.get("task") or "").strip():
        lines.append(ir["task"].strip())          # 任务正文住 user 段，system 段一个字节不动
    lines += ["mandate=" + _sorted_json(head), "accept=" + _sorted_json(accept)]
    if ir.get("requirements"):
        # T9：已澄清的需求进入 user 段；system 字节不动。
        lines.append("requirements=" + _sorted_json(ir["requirements"]))
    ctx = ctx_delta or {}
    if ctx.get("obs"):
        # 执行体代跑观察后回填：只回结构化事实，不回文件全文（回全文会锚定旧接口）
        lines.append("obs=" + _sorted_json(ctx["obs"]))
    if ctx.get("omitted"):
        # T7：预算放不下的归档条目，显式给指针；不静默丢
        lines.append("omitted=" + _sorted_json(sorted(ctx["omitted"])))
    if ctx.get("search"):
        # T7 v1.7.3：按需检索只回 snippet + 指针，不把全量原文塞回来
        lines.append("search=" + _sorted_json(ctx["search"]))
    if ctx.get("verify"):
        # 上一轮 verify 的结论与证据：失败时模型需要知道哪条断言挂了，不是只知道「失败了」
        lines.append("verify=" + _sorted_json(ctx["verify"]))
    if ctx.get("pinned"):
        lines.append("pinned=" + _sorted_json(sorted(ctx["pinned"])))
    if ctx.get("delta"):
        lines.append("delta=" + _sorted_json(ctx["delta"]))
    if ctx.get("error"):
        # 上一轮被拦的具体原因。比只说「失败了」有用得多：签名被改 / 删减过多 / 语法错
        lines.append("error=" + str(ctx["error"]))
    if ctx.get("refuse"):
        # 硬上限的回填：明确告诉它别再观察，而不是只说「已观察 N 次」
        lines.append(f"refuse=已观察 {ctx['refuse']} 2 次，本轮禁止再写 need: observe；"
                     f"必须给出 mut（附完整函数源码）或明确说明做不了。")
    return "\n".join(lines) + "\n"


def assemble(ir: dict, slot: str = "v_project", ctx_delta: dict | None = None,
             protocol: dict | None = None) -> dict:
    proto = protocol or load_protocol()
    return {
        "system": build_system(slot, proto),
        "user": build_user(ir, ctx_delta),
        "additional_kwargs": {"hit_rate_target": proto["pricing"]["baseline_blended"]},
    }


SLOTS = tuple(load_protocol()["slots"]["order"])
