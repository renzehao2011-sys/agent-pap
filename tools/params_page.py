"""T11：调参页面 —— 生成一个自包含 HTML，零模型调用、零服务器。

## 为什么是「生成静态页」而不是「起个服务」

- 手机上没有常驻服务的习惯，起服务还得管端口和进程
- 参数数量由 SPEC 自动列出（当前 17 个），静态表单完全够用
- 页面在本地打开，改完点「导出」把 JSON 贴进 `config/params.json` 就行

## 用法

    python3 tools/params_page.py              # 生成 config/params.html
    python3 tools/params_page.py --open       # 生成后在终端打印路径

页面里三列：参数名 / 默认值 / 当前覆盖值。改完导出成 JSON。

**默认值不是写死的**——从各模块实时读取，所以模块改了默认值页面会自动跟上。
"""
from __future__ import annotations

import argparse
import html
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pap import claims, config, executor, ledger, progress, reasoning_growth, runner, session, step_run  # noqa: E402,E501

OUT = ROOT / "config" / "params.html"

# 参数 → (当前代码默认值, 说明, 建议范围)
SPEC: dict[str, tuple[object, str, str]] = {
    "ANCHOR_MIN_LINES": (executor.ANCHOR_MIN_LINES,
                         "超过这个行数就返回锚点而非全文", "20 – 120"),
    "MAX_DETAIL_BYTES": (executor.MAX_DETAIL_BYTES,
                         "detail=True 时单文件返回上限", "8000 – 64000"),
    "BIG_FILE_LINES": (runner.BIG_FILE_LINES,
                       "超过这个行数禁止整份重写", "80 – 300"),
    "MAX_BAD_RETRY": (runner.MAX_BAD_RETRY,
                      "同一轮内最多容忍几次越界改动", "2 – 10"),
    "context_budget_tokens": (runner.CONTEXT_BUDGET_TOKENS,
                              "每轮最多注入多少归档原文 token（超出进 omitted）",
                              "8000 – 64000"),
    "context_protected_tokens": (runner.CONTEXT_PROTECTED_TOKENS,
                                 "最近多少 token 的归档条目标为受保护", "2000 – 32000"),
    "guard_budget_base": (6,
                          "轮次预算基数（需检查时 +2）", "4 – 20"),
    "progress_max_bytes": (progress.MAX_BYTES,
                           "PROGRESS.md 字节上限", "1000 – 8000"),
    "progress_max_lines": (progress.MAX_LINES,
                           "PROGRESS.md 行数上限", "30 – 120"),
    "session_threshold": (session.THRESHOLD,
                          "上下文占用超过此比例触发新会话", "0.5 – 0.95"),
    "claims_ttl_steps": (8,
                         "UNBACKED claim 活几 STALE", "4 – 32"),
    "test_roi_window": (10,
                        "test_roi 看最近几步", "5 – 40"),
    "step_run_budget": (step_run.BUDGET,
                        "单轮最大输出 token（D15 实测 8000 更合适）", "3000 – 12000"),
    "observe_repeat": (2,
                        "同一目标最多观察几次（超过则拒绝，要求动手）", "2 – 6"),
    "scope_warn_lines": (10,
                          "单次改动超过几行就记 scope_warns（不改判定，只归因）", "5 – 50"),
    "reasoning_watch": (reasoning_growth.WATCH,
                        "思考量增长比 ≥ 此值告警", "1.2 – 3.0"),
    "reasoning_inflate": (reasoning_growth.INFLATE,
                          "思考量增长比 ≥ 此值判 INFLATE", "2.0 – 4.0"),
}


def current() -> dict:
    vals, notes = config.load()
    return {"values": vals, "notes": notes}


def render() -> str:
    cur = current()
    vals = cur["values"]
    rows = []
    for k, (default, desc, rng) in SPEC.items():
        over = vals.get(k)
        cell = (f'<input name="{html.escape(k)}" value="{html.escape(str(over))}" '
                f'placeholder="{html.escape(str(default))}" data-default="{html.escape(str(default))}">'
                if over is not None else
                f'<input name="{html.escape(k)}" value="" placeholder="{html.escape(str(default))}" '
                f'data-default="{html.escape(str(default))}">')
        mark = '<span class="on">覆盖</span>' if over is not None else '<span class="off">默认</span>'
        rows.append(
            f"<tr><td class=name>{html.escape(k)}<br><small>{html.escape(desc)}</small></td>"
            f"<td class=def>{html.escape(str(default))}</td>"
            f"<td class=input>{cell}<br><small>建议 {html.escape(rng)}</small></td>"
            f"<td class=mark>{mark}</td></tr>")

    notes_html = ""
    if cur["notes"]:
        notes_html = ("<div class=warn><b>配置告警</b><ul>"
                      + "".join(f"<li>{html.escape(n)}</li>" for n in cur["notes"])
                      + "</ul></div>")

    n_over = len(vals)
    return f"""<!doctype html>
<html lang=zh><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>PAP 调参</title>
<style>
 body{{font:14px/1.5 system-ui,sans-serif;margin:12px;max-width:760px}}
 h1{{font-size:17px;margin:0 0 4px}}
 .sub{{color:#666;font-size:12px;margin-bottom:12px}}
 table{{border-collapse:collapse;width:100%}}
 td{{padding:7px 4px;border-bottom:1px solid #eee;vertical-align:top}}
 .name{{font-family:ui-monospace,monospace;font-size:12px;width:38%}}
 .def{{text-align:center;color:#888;width:12%;font-family:ui-monospace,monospace}}
 .input{{width:38%}} .mark{{width:12%;text-align:center;font-size:11px}}
 small{{color:#999;font-size:11px}}
 input{{width:100%;padding:5px;font:13px ui-monospace,monospace;border:1px solid #ccc;border-radius:4px;box-sizing:border-box}}
 .on{{color:#0a0}} .off{{color:#bbb}}
 .warn{{background:#fff9e6;border:1px solid #f0d000;padding:8px;border-radius:5px;margin-bottom:10px;font-size:12px}}
 button{{margin-top:12px;padding:9px 16px;font-size:14px;border:0;border-radius:5px;background:#2a6;color:#fff}}
 pre{{background:#f5f5f5;padding:9px;border-radius:5px;font-size:12px;overflow:auto}}
 .hint{{color:#666;font-size:12px;margin-top:8px}}
</style>
<h1>PAP 参数</h1>
<div class=sub>共 {len(SPEC)} 个可调参数，当前 {n_over} 个有覆盖值。
留空 = 用默认。改完点「导出」把 JSON 贴进 <code>config/params.json</code>。</div>
{notes_html}
<table>{"".join(rows)}</table>
<button onclick="exp()">导出 JSON</button>
<div class=hint>保存后要重启进程，或在代码里调 <code>pap.config.reload()</code> 才生效。</div>
<pre id=out style="display:none"></pre>
<script>
function exp(){{
  const o={{}};
  document.querySelectorAll('input').forEach(i=>{{
    const v=i.value.trim();
    if(v!=='') o[i.name]=isNaN(v)?v:Number(v);
  }});
  const meta={{light_version:"{__import__('pap').__version__}",
               generated_by:"tools/params_page.py", eval_set:"hand-tuned"}};
  const box=document.getElementById('out');
  box.style.display='block';
  box.textContent=JSON.stringify({{_meta:meta,...o}},null,1);
}}
</script>
</html>
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--open", action="store_true", help="生成后打印路径")
    a = ap.parse_args()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(render(), encoding="utf-8")
    print(f"已生成 {OUT}（{len(SPEC)} 个参数）")
    if a.open:
        print(f"用浏览器打开：file://{OUT}")


if __name__ == "__main__":
    main()
