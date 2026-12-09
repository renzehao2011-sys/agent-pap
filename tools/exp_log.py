"""实验日志：让每个结果都能追回「哪版代码、什么种子」。

## 为什么需要它（S3 / `docs/TWO_LINES.md §13`）

`experiments/out/*.json` 只有结果，**没有 commit 和 seed**。
2026-12-09 实测：13 个结果文件里，带 `commit` 的 0 个，带 `seed` 的 0 个。

后果是换个时间重跑得到不同结果，**查不出为什么**：
可能是代码变了，可能是采样抖了，也可能金标集改了。

三条都归零，等于**任何一个实验结论都无法复现**。

## 九字段（§13 定的，不自己加）

```
timestamp, commit, profile, layer, param_json,
eval_version, seed, metric_json, note
```

| 字段 | 为什么必须 |
|---|---|
| `commit` | 不知道跑的是哪版，等于不知道结果属于谁 |
| `profile` | light / heavy，同一参数在两条线结果不同 |
| `layer` | 调的是哪一层，否则归因无从谈起 |
| `param_json` | 这次改了什么 |
| `eval_version` | 金标集变了，历史结果就不可比 |
| `seed` | 本项目实测：同配置跑四次通过数 8/9、6/9、6/9、7/9 |
| `metric_json` | 局部指标 + 端到端，不能只有 PASS/FAIL |

## 三个刻意的设计

### 1. `seed` 默认不是 0，是 `none`

如果默认 0，「没传种子」和「传了 0」就分不清 —— 那是 ERR-023 的形状
（字段有值，但值是编的）。

传 `None` 会写成 `none` 并**在 `note` 里补一句说明**，让将来的自己知道
这不是「用种子 0 跑的」，而是「压根没设种子」。

### 2. `commit` 拿不到就写 `unknown`，不编一个

不在 git 仓库里（拷贝到别处跑）时 `git rev-parse` 会失败。
写 `unknown` 是诚实的；写一个假 hash 会让日志看起来完整但完全没用。

### 3. `eval_version` 是金标集的内容 hash，不是版本号

版本号会变（v1.6.0 → v1.6.1 可能只是文档改动），但金标集没变。
用 `golden/cases/*.json` 合并后的 sha256 前 8 位，才能回答
「这次跑的金标和上次是不是同一批」。

## 用法

    from tools.exp_log import record

    record(profile="light", layer="L2", param={"guard_budget_base": 6},
           seed=1234, metric={"pass": 2, "n": 3}, note="D17 g21")

    # 不设种子的实验（明确声明，不是忘了）
    record(..., seed=None)

    # 只读最近几条
    python3 -m tools.exp_log --tail 5
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOG = ROOT / "experiments" / "out" / "log.tsv"

#: 字段顺序固定 —— 追加写的 tsv 不能改列序，否则旧行全错位
FIELDS = ("timestamp", "commit", "profile", "layer", "param_json",
          "eval_version", "seed", "metric_json", "note", "script_hash")

#: 合法的 profile
PROFILES = {"light", "heavy"}


def _commit() -> str:
    """当前 commit 短 hash；拿不到就是 unknown。"""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT, capture_output=True, text=True, timeout=5)
        h = out.stdout.strip()
        return h if out.returncode == 0 and h else "unknown"
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return "unknown"


def script_hash() -> str:
    """**产生这条记录的脚本**的内容 hash（ERR-011）。

    为什么需要：`commit` 记的是「哪版代码」，但实验脚本改了之后，
    同一 commit 下重跑会得到不同结果，而 commit 并没变。
    ERR-011 就是这么来的 —— 脚本依赖变了（conftest 没注入），
    它之前攒的 14 次结果全作废，但**结果文件里查不出脚本变过**。

    取 `sys.argv[0]`：那是被执行的脚本。在 REPL / 测试里执行时取不到，
    返回 `unknown` 而不是编一个值。
    """
    import sys
    argv0 = (sys.argv[0] or "").strip()
    if not argv0 or argv0 in ("-c", "-m", ""):
        return "unknown"
    p = pathlib.Path(argv0)
    if not p.is_absolute():
        p = pathlib.Path.cwd() / p
    if not p.is_file():
        return "unknown"
    try:
        return hashlib.sha256(p.read_bytes()).hexdigest()[:12]
    except OSError:
        return "unknown"


def eval_version() -> str:
    """金标集的内容 hash（前 8 位）。

    用内容而不是版本号：v1.6.0 → v1.6.1 可能只改了文档，
    金标集没变，那两次的历史结果仍然可比。
    """
    h = hashlib.sha256()
    for f in sorted((ROOT / "golden" / "cases").glob("*.json")):
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()[:8]


def _json(v) -> str:
    """参数/指标序列化成一行 —— tsv 里不能有换行或 tab。"""
    s = json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return s.replace("\t", " ").replace("\n", " ")


def record(profile: str, layer: str, param: dict, seed: int | None,
           metric: dict, note: str = "", *, log: pathlib.Path | None = None) -> dict:
    """追加一行实验记录。返回写入的行（便于测试与调试）。

    `seed=None` 表示「这次实验没有设定种子」，会写成 `none` 并在 note 里标注。
    **不要为了填满字段而随便给个 0** —— 那会让「没设」和「设了 0」永远分不清。
    """
    if profile not in PROFILES:
        raise ValueError(f"profile 必须是 {PROFILES} 之一，得到 {profile!r}")
    if not layer:
        raise ValueError("layer 不能为空（调的是哪一层）")
    if not isinstance(param, dict) or not isinstance(metric, dict):
        raise ValueError("param / metric 必须是 dict")

    notes = [note] if note else []
    if seed is None:
        notes.append("seed=none（未设定种子，不是种子 0）")
    if not metric:
        notes.append("metric 为空（这个实验没有量出任何东西）")

    row = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "commit": _commit(),
        "profile": profile,
        "layer": layer,
        "param_json": _json(param),
        "eval_version": eval_version(),
        "seed": "none" if seed is None else str(seed),
        "metric_json": _json(metric),
        "note": " | ".join(notes).replace("\t", " ").replace("\n", " "),
        "script_hash": script_hash(),
    }

    log = log or LOG
    log.parent.mkdir(parents=True, exist_ok=True)
    new = not log.exists()
    with log.open("a", encoding="utf-8") as f:
        if new:
            f.write("\t".join(FIELDS) + "\n")
        f.write("\t".join(row[k] for k in FIELDS) + "\n")
    return row


def read(log: pathlib.Path | None = None) -> list[dict]:
    """读全部记录。表头缺失或有行错位会报错 —— 静默吞掉等于没日志。"""
    log = log or LOG
    if not log.exists():
        return []
    lines = log.read_text(encoding="utf-8").splitlines()
    if not lines:
        return []
    head = lines[0].split("\t")
    # 兼容旧表头（9 列，没有 script_hash）：历史行照读，新行才有这列。
    # 不能因为加了一列就让之前的日志全部作废 —— 那等于把 ERR-011 的教训反着犯。
    if tuple(head) == FIELDS:
        cols = FIELDS
    elif tuple(head) == FIELDS[:-1]:
        cols = FIELDS[:-1]
    else:
        raise ValueError(f"表头不符：{head} != {list(FIELDS)}")
    out = []
    for i, ln in enumerate(lines[1:], 2):
        parts = ln.split("\t")
        if len(parts) != len(cols):
            raise ValueError(f"第 {i} 行有 {len(parts)} 列，应为 {len(cols)}")
        row = dict(zip(cols, parts))
        row.setdefault("script_hash", "")      # 旧行没有这列
        out.append(row)
    return out


def main() -> int:
    args = sys.argv[1:]
    rows = read()
    if "--tail" in args:
        i = args.index("--tail")
        n = int(args[i + 1]) if i + 1 < len(args) else 5
        rows = rows[-n:]
    if not rows:
        print("还没有实验记录")
        return 0
    for r in rows:
        print(f"{r['timestamp']}  {r['commit']:<9} {r['profile']:<5} {r['layer']:<4} "
              f"seed={r['seed']:<6} eval={r['eval_version']}")
        if r["param_json"] != "{}":
            print(f"    param  {r['param_json'][:90]}")
        print(f"    metric {r['metric_json'][:90]}")
        if r["note"]:
            print(f"    note   {r['note'][:90]}")
    print(f"\n合计 {len(rows)} 条")
    return 0


if __name__ == "__main__":
    sys.exit(main())
