"""链路审计：找出「值传丢了但过程看起来正常」的写法。

三处静默缺陷（ERR-007 / ERR-009 / ERR-010）的共性是：
**A 把东西传给 B，B 没收到或收到错的，而日志一切正常。**

它们分别长这样：

    ctx_delta["delta"] = list(expand)        # 只拿到键，没拿到值
    obs_ctx["__error__"] 存在但没进 ctx_delta   # 值在原地，没往下传
    {"applied": True, "added": name}          # 返回值没有区分替换和新增

这类问题**不会报错**，只能靠自己审。所以把它做成扫描：

    python3 tools/chain_audit.py          # 扫描
    python3 tools/chain_audit.py -v       # 带上下文

退出码 1 表示发现可疑点（可接进 CI，也可先只观察）。
"""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

# 每条规则：id / 说明 / 为什么危险 / 正则 / 反例（正则，命中则豁免）
RULES = [
    {
        # 只抓真实缺陷形状：把 list(<某个变量>) 的结果【赋给下游要用的槽】。
        # 原规则连 sorted() 和 list(prefix) 都报，32 处里 29 处是噪声——
        # 规则太宽的扫描器不会有人看。
        "id": "CHAIN-KEYS",
        "why": "list(dict) 只给键。赋值给下游槽位时，下游拿到的是路径名不是内容",
        "re": re.compile(r"\w+\[[\"'][^\"']+[\"']\]\s*=\s*list\(\s*[a-zA-Z_][\w\.]*\s*\)"),
        # 豁免要能匹配带点的属性访问：list(res.turn_tokens)。
        # 原来只写 \w+，导致 list(obj.attr) 这种最常见的形态**永远无法豁免**
        # —— 要么改代码迎合正则，要么正则放宽。正则错了就改正则。
        "ok": re.compile(r"list\(\s*(range|zip|enumerate|str|map|filter)|"
                         r"=\s*list\(\s*[\w\.]+\s*\)\s*#\s*ok"),
        "note": "要传值写 [d[k] for k in d]；确要传键，行尾加 # ok 说明理由",
    },
    {
        "id": "CHAIN-INTERNAL",
        "why": "以 __ 开头的内部键若进了输出，会被下游当成正常数据",
        "re": re.compile(r"\{[^}]*k\s*!=?\s*[\"']__\w+[\"'][^}]*\}|"
                         r"if\s+k\s*!=\s*[\"']__\w+[\"']"),
        "ok": re.compile(r"startswith\([\"']__[\"']\)"),
        "note": "过滤内部键用 not k.startswith('__')，逐个列举会漏",
    },
    {
        "id": "CHAIN-BOOL",
        "why": "返回值只有 Success 一种形态，调用方无法区分「替换」和「新增」",
        "re": re.compile(r"return\s*\{\s*[\"'](applied|ok|success)[\"']\s*:\s*True"),
        "ok": re.compile(r"[\"'](added|replaced|kind|action|changed)[\"']\s*:"),
        "note": "成功返回值必须同时说明「改了什么」：added / replaced / changed",
    },
    {
        "id": "CHAIN-TAUTO",
        "why": "恒真断言让测试永远绿，却没有测任何东西",
        "re": re.compile(r"assert\s+.*\s+if\s+False\s+else\s+|assert\s+True\b|"
                         r"assert\s+.*\bor\s+True\b"),
        "ok": re.compile(r"write_text|Path\("),
        "note": "断言必须能红：故意改坏被测代码一次，确认它变红",
    },
]


# 这些文件是「故意写错给人看」的样本，扫它们只会制造噪声。
SKIP_FILES = {"test_chain_audit.py"}

# 行尾写 # chain:ok 表示「这里安全，理由如下」——必须同时给出理由，否则不算豁免。
EXEMPT = "# chain:ok"


def scan(path: pathlib.Path) -> list[dict]:
    hits = []
    if path.name in SKIP_FILES:
        return hits
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (UnicodeDecodeError, OSError):
        return hits
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith("#") or stripped.startswith('"'):
            continue
        if EXEMPT in line and len(line.split(EXEMPT)[-1].strip()) >= 4:
            continue
            continue
        for rule in RULES:
            if not rule["re"].search(line):
                continue
            if rule["ok"].search(line):
                continue
            hits.append({"file": path, "line": i, "text": stripped, "rule": rule})
    return hits


def main(argv: list[str]) -> int:
    verbose = "-v" in argv
    files = [p for p in ROOT.rglob("*.py")
             if "__pycache__" not in p.parts
             and not p.name.startswith("chain_audit")]
    hits = [h for p in files for h in scan(p)]

    # 按规则分组
    by_rule: dict[str, list[dict]] = {}
    for h in hits:
        by_rule.setdefault(h["rule"]["id"], []).append(h)

    if not hits:
        print(f"扫描 {len(files)} 个文件：未发现可疑的值传递写法")
        return 0

    print(f"扫描 {len(files)} 个文件：{len(hits)} 处需要人工确认\n")
    for rid, group in by_rule.items():
        rule = group[0]["rule"]
        print(f"{rid}  ({len(group)} 处)")
        print(f"  为什么: {rule['why']}")
        print(f"  怎么改: {rule['note']}")
        for h in group:
            rel = h["file"].relative_to(ROOT)
            print(f"    {rel}:{h['line']}  {h['text'][:90]}")
            if verbose:
                print()
        print()
    print("以上不全是缺陷——但每一处都要能说出「为什么这里安全」。")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
