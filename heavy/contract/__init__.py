"""Heavy 线的产物契约：`config/params.json` 的规范与校验。

## 为什么需要契约

Heavy 线产出参数，Light 线读取。**两侧代码零耦合**，唯一的接口是文件。
文件格式一旦漂移，两边都不知道 —— 这是最典型的静默失效。

所以契约必须：

1. 有 schema（键名、类型、范围）
2. 有校验器（Heavy 发布前、Light 读取前都能验）
3. 有版本对齐（参数是为**某个 Light 版本**搜的，版本不对就是无效参数）

第 3 条最容易漏：同样一组参数，在 1.5.0 上是最优，在 1.6.0 上可能有害，
因为默认值和代码逻辑都变了。

## 用法

    from heavy.contract import validate, example

    errs = validate(open("config/params.json").read())
    if errs:
        print("不能发布：", errs)

    print(example())     # 带注释的完整示例
"""
from __future__ import annotations

import json
from typing import Any

#: 每个参数的规范：类型、范围、单位、说明
#: 范围来自 Light 线的 `pap/config.py:OVERRIDABLE` 与 `tools/params_page.py` 的 SPEC。
#: **两边必须一致** —— `tests/test_contract_sync.py` 强制。
SPEC: dict[str, dict[str, Any]] = {
    "ANCHOR_MIN_LINES": {
        "type": int, "min": 10, "max": 400,
        "unit": "行", "doc": "低于这个行数的文件 observe 直接给全文"},
    "MAX_DETAIL_BYTES": {
        "type": int, "min": 1000, "max": 200000,
        "unit": "字节", "doc": "大文件展开时最多回传多少字节"},
    "BIG_FILE_LINES": {
        "type": int, "min": 50, "max": 2000,
        "unit": "行", "doc": "超过这个行数禁止整份重写"},
    "MAX_BAD_RETRY": {
        "type": int, "min": 1, "max": 20,
        "unit": "次", "doc": "同一轮内最多容忍几次越界改动"},
    "context_budget_tokens": {
        "type": int, "min": 8000, "max": 64000,
        "unit": "token", "doc": "每轮最多注入多少归档原文，超出进 omitted"},
    "context_protected_tokens": {
        "type": int, "min": 2000, "max": 32000,
        "unit": "token", "doc": "最近多少 token 的归档条目标为受保护"},
    "guard_budget_base": {
        "type": int, "min": 2, "max": 30,
        "unit": "轮", "doc": "任务的基础轮次预算"},
    "progress_max_bytes": {
        "type": int, "min": 512, "max": 65536,
        "unit": "字节", "doc": "推进记录的字节上限"},
    "progress_max_lines": {
        "type": int, "min": 10, "max": 500,
        "unit": "行", "doc": "推进记录的行数上限"},
    "session_threshold": {
        "type": float, "min": 0.0, "max": 1.0,
        "unit": "", "doc": "会话相似度阈值"},
    "claims_ttl_steps": {
        "type": int, "min": 1, "max": 100,
        "unit": "步", "doc": "证据的存活步数"},
    "test_roi_window": {
        "type": int, "min": 3, "max": 200,
        "unit": "次", "doc": "算测试 ROI 的滑动窗口"},
    "step_run_budget": {
        "type": int, "min": 100, "max": 100000,
        "unit": "token", "doc": "单步的输出预算"},
    "observe_repeat": {
        "type": int, "min": 1, "max": 6,
        "unit": "次", "doc": "同一目标最多观察几次"},
    "reasoning_watch": {
        "type": float, "min": 1.0, "max": 10.0,
        "unit": "倍", "doc": "思考量增长的 WATCH 阈值"},
    "reasoning_inflate": {
        "type": float, "min": 1.0, "max": 20.0,
        "unit": "倍", "doc": "思考量增长的 INFLATE 阈值"},
    "scope_warn_lines": {
        "type": int, "min": 3, "max": 200,
        "unit": "行", "doc": "单次改动超过多少行记 scope_warns"},
}

#: `_meta` 的必填键
META_REQUIRED = ("generated_by", "generated_at", "light_version")


def validate(text: str, *, light_version: str | None = None) -> list[str]:
    """校验一份 params.json 文本。返回错误列表，空表示通过。

    light_version 传入时额外检查版本是否匹配 —— 参数是为某个 Light 版本搜的，
    版本不同就是无效参数（代码默认值可能已经变了）。
    """
    errs: list[str] = []
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return [f"不是合法 JSON：{exc}"]

    if not isinstance(data, dict):
        return ["顶层必须是对象"]

    meta = data.get("_meta")
    if meta is None:
        errs.append("缺 _meta 段（发布产物必须能追溯来源）")
    elif not isinstance(meta, dict):
        errs.append("_meta 必须是对象")
    else:
        for k in META_REQUIRED:
            if k not in meta:
                errs.append(f"_meta 缺 {k}")
        lv = meta.get("light_version")
        if light_version and lv and lv != light_version:
            errs.append(
                f"参数是为 Light {lv} 搜的，当前是 {light_version} —— "
                f"代码默认值可能已变，这组参数不再有效")

    unknown = [k for k in data if k != "_meta" and k not in SPEC]
    if unknown:
        errs.append(f"未知参数：{', '.join(unknown)}（拼错了还是 Light 已删？）")

    for key, spec in SPEC.items():
        if key not in data:
            continue          # 允许只覆盖部分参数
        val = data[key]
        if isinstance(val, bool) or not isinstance(val, spec["type"]):
            errs.append(f"{key} 类型应为 {spec['type'].__name__}，实际 {type(val).__name__}")
            continue
        lo, hi = spec["min"], spec["max"]
        if not (lo <= val <= hi):
            errs.append(f"{key}={val} 超出范围 [{lo}, {hi}]")
    return errs


def example(light_version: str = "1.6.0") -> str:
    """生成一份带完整 _meta 的示例。"""
    body = {
        "_meta": {
            "generated_by": "heavy/search/grid.py",
            "generated_at": "2026-12-07",
            "light_version": light_version,
            "eval_set": "golden-v1 (n=26)",
            "baseline": "default @ v1.6.0",
        },
        "ANCHOR_MIN_LINES": 40,
        "MAX_DETAIL_BYTES": 32000,
        "BIG_FILE_LINES": 150,
        "guard_budget_base": 6,
        "observe_repeat": 2,
        "scope_warn_lines": 10,
    }
    return json.dumps(body, ensure_ascii=False, indent=1)


def describe() -> str:
    """人类可读的参数表。"""
    lines = [f"{'参数':<22}{'类型':<8}{'范围':<16}{'单位':<6}说明"]
    for k, s in SPEC.items():
        rng = f"[{s['min']}, {s['max']}]"
        lines.append(f"{k:<22}{s['type'].__name__:<8}{rng:<16}{s['unit']:<6}{s['doc']}")
    return "\n".join(lines)
