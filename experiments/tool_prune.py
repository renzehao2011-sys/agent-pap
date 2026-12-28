"""tool_prune.py —— 工具清单剪枝复核：全量 / 核心 / 任务选择。

本机 protocol 只有 observe/act/verify 三个，且三个都真需要，砍了必掉质量 —— 测不出收益。
所以模拟真实仓库的规模：3 个真工具 + 9 个与本任务无关的工具。

注意这两组都**看得见同样的任务与同样的参考实现**，唯一差别是工具清单长短。
这样测的才是「工具噪声」本身，不是「给不给工具」。

预注册三条件：全量 12、核心 observe/act/verify、核心 + 任务命中工具；
每个任务的工具条件按该任务文本计算，不再用固定 probe。
"""
from __future__ import annotations

import json
import pathlib
import statistics
import sys
import time

import ab
import prune_baseline as PB
from pap import select_tools as ST

ROOT = pathlib.Path(__file__).resolve().parent
REPEATS = 5
BUDGET = 5000
MODEL = "deepseek-flash"

TOOLS = {
    "observe": {"desc_cn": "采集当前状态，返回结构化 observation 与 hash",
                "triggers": ["读", "查看", "现状", "观察", "采集"]},
    "act": {"desc_cn": "产出变更，默认产 diff，不产 apply",
            "triggers": ["改", "修改", "实现", "新增", "修复", "给出"]},
    "verify": {"desc_cn": "判定变更是否满足断言，返回 PASS 或 FAIL",
               "triggers": ["测试", "验证", "断言", "跑"]},
    "git_commit": {"desc_cn": "把工作区改动提交为一个 commit",
                   "triggers": ["提交", "commit"]},
    "deploy": {"desc_cn": "把构建产物发布到目标环境",
               "triggers": ["发布", "部署", "上线"]},
    "notify": {"desc_cn": "给指定用户发一条站内通知",
               "triggers": ["通知", "提醒"]},
    "search_web": {"desc_cn": "检索公开网页并返回摘要",
                   "triggers": ["搜索", "检索", "查资料"]},
    "http_get": {"desc_cn": "发起 HTTP GET 请求",
                 "triggers": ["请求", "接口", "http"]},
    "sql_query": {"desc_cn": "对只读副本执行 SQL 查询",
                  "triggers": ["查询", "sql", "数据库"]},
    "image_resize": {"desc_cn": "按尺寸缩放图片",
                     "triggers": ["图片", "缩放"]},
    "send_email": {"desc_cn": "发送邮件",
                   "triggers": ["邮件", "email"]},
    "cron_schedule": {"desc_cn": "登记一个定时任务",
                      "triggers": ["定时", "cron"]},
}

FULL = "\n".join(f"- {n}: {s['desc_cn']}" for n, s in sorted(TOOLS.items()))
BODY = PB.strip_to_contracts(PB.BASELINE)
RESULT_FILE = "tool_prune_recheck.json"


def condition_tools(task: str, tools: dict) -> dict[str, list[str]]:
    """The three pre-registered conditions: full / core / selected+core."""
    return {
        "full": sorted(tools),
        "core": [name for name in ST.CORE_TOOLS if name in tools],
        "selected": ST.select_with_core(task, tools),
    }


def task_text(spec: dict) -> str:
    return ("修改 src/coupon.py 的 stack(price, coupons)。" + spec["spec"] +
            "\n现有内容：\n```python\n" + BODY + "```\n给出完整新内容。")


def condition_block(task: str, key: str, tools: dict = TOOLS) -> str:
    names = condition_tools(task, tools)[key]
    return "\n".join(f"- {name}: {tools[name]['desc_cn']}" for name in names)


def run(cond_key: str, label: str) -> list[dict]:
    rows = []
    for spec in ab.TASKS:
        task = task_text(spec)
        names = condition_tools(task, TOOLS)[cond_key]
        block = condition_block(task, cond_key)
        user = task + "\n可用工具：\n" + block + "\n"
        for i in range(1, REPEATS + 1):
            start = time.monotonic()
            r = ab._call("你输出代码，不解释。", user, BUDGET, MODEL)
            elapsed_ms = round((time.monotonic() - start) * 1000, 1)
            code = ab._extract_code(r["text"])
            ok, _ = ab._apply_and_test(spec, code) if code else (False, "")
            rows.append({"cond": label, "task": spec["id"], "run": i,
                         "out": r["out"], "pass": ok,
                         "n_tools": len(names), "block_bytes": len(block),
                         "elapsed_ms": elapsed_ms})
            print(f"{label} {spec['id']:12s} #{i} out={r['out']:4d} pass={'y' if ok else 'n'}",
                  flush=True)
    return rows


def main() -> int:
    example = task_text(ab.TASKS[0])
    conditions = condition_tools(example, TOOLS)
    full_label = f"全量{len(TOOLS)}"
    labels = (
        ("full", full_label),
        ("core", "核心3"),
        ("selected", "选中(含核心)"),
    )
    blocks = {
        label: "\n".join(
            f"- {n}: {TOOLS[n]['desc_cn']}" for n in conditions[key])
        for key, label in labels
    }
    selected = conditions["selected"]
    print("── 选择器（示例任务）──")
    print(f"  全量/核心/选中 = {len(conditions['full'])}/"
          f"{len(conditions['core'])}/{len(selected)} 个")
    print(f"  选中 {selected}")

    rows: list[dict] = []
    for key, label in labels:
        rows += run(key, label)

    print("\n── 工具剪枝（coupon 6×5，三条件）──")
    print(f"{'条件':16s} {'工具数':>5} {'字节':>6} {'PASS':>8} "
          f"{'out中位':>8} {'打满':>5} {'延迟':>9}")
    stat = {}
    for key, label in labels:
        block_text = blocks[label]
        sel = [r for r in rows if r["cond"] == label]
        p = sum(x["pass"] for x in sel)
        om = statistics.median(x["out"] for x in sel)
        full = sum(1 for x in sel if x["out"] >= BUDGET)
        n = round(statistics.mean(
            x.get("n_tools", len(conditions[key])) for x in sel), 1)
        block_bytes = round(statistics.mean(
            x.get("block_bytes", len(block_text)) for x in sel), 1)
        latency_ms = round(statistics.mean(
            x.get("elapsed_ms", 0) for x in sel), 1)
        stat[label] = {"n_tools": n, "bytes": block_bytes, "pass": p,
                       "total": len(sel), "med": om, "full": full,
                       "latency_ms": latency_ms}
        print(f"{label:16s} {n:5.1f} {block_bytes:6.1f} "
              f"{p:3d}/{len(sel)} {om:8.0f} {full:3d}/{len(sel)} "
              f"{latency_ms:8.1f}ms")

    a, b, c = stat[full_label], stat["核心3"], stat["选中(含核心)"]
    drop_full = (a["n_tools"] - c["n_tools"]) / a["n_tools"] * 100
    drop_core = (b["n_tools"] - c["n_tools"]) / b["n_tools"] * 100
    print("\n── 判据 ──")
    print(f"  对全量削减 {drop_full:.0f}%（{a['n_tools']} → {c['n_tools']}）")
    print(f"  对核心削减 {drop_core:.0f}%（{b['n_tools']} → {c['n_tools']}）")
    print(f"  PASS 全量/核心/选中 = {a['pass']}/{a['total']} / "
          f"{b['pass']}/{b['total']} / {c['pass']}/{c['total']}")
    ok = c["pass"] >= a["pass"] and drop_full >= 50
    print(f"  ⇒ {'成立：保留能力边界后剪枝不掉质量' if ok else '不成立：仍需更多样本/改进选择器'}")
    (ROOT / "results" / RESULT_FILE).write_text(
        json.dumps({"model": MODEL, "repeats": REPEATS, "budget": BUDGET,
                    "conditions": conditions, "stat": stat, "rows": rows},
                   ensure_ascii=False, indent=2),
        encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
