"""code_anchors.py —— 代码的锚点化。ui_prune 的同构，但多一样东西：调用关系。

ui_prune 把 40KB 的 UI 树压成「序号|类名|文本|bounds|标记」，因为点击只需要这几个属性。
代码的对应物是「行号|类型|名字|签名|首句摘要|调用了谁」——

前五项照抄 ui_prune 的取舍（只留有决策价值的单元与属性，函数体/注释/格式全丢），
第六项是代码特有的：**UI 树是扁平的，代码是图**。没有调用关系，锚点只能回答「有什么」，
回答不了「改这里会影响谁」，而那正是改动前最需要的一个问题。

刻意不做的：不做摘要、不调模型。锚点必须是确定性的纯函数——
它是上下文预算的工具，一旦自己也要花推理，账就算不平了。
"""
from __future__ import annotations

import ast


def _sig(node: ast.AST, src_lines: list[str]) -> str:
    """签名压成一行。取源码首行比 ast.unparse 快，且保留作者的注解写法。"""
    line = src_lines[node.lineno - 1].strip()
    if line.endswith(":"):
        return line[:-1]
    return line[:120]


def _first_sentence(node: ast.AST) -> str:
    doc = ast.get_docstring(node) or ""
    if not doc:
        return ""
    head = doc.strip().splitlines()[0].strip()
    return head[:60]


def _calls(node: ast.AST, local: set[str]) -> list[str]:
    """本函数体内调用了哪些**本文件内**的函数。外部库调用不算——那不是改动影响面。"""
    got = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            fn = sub.func
            name = getattr(fn, "id", None) or getattr(fn, "attr", None)
            if name in local:
                got.add(name)
    got.discard(getattr(node, "name", None))
    return sorted(got)


def anchors(src: str) -> str:
    """返回锚点表。一行一个可改单元，模块级常量单独一行。"""
    tree = ast.parse(src)
    lines = src.splitlines()
    local = {n.name for n in ast.walk(tree)
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}

    rows: list[str] = []
    for node in tree.body:                      # 只走顶层，嵌套函数归它的父级
        if isinstance(node, ast.ClassDef):
            rows.append(f"{node.lineno}|C|{node.name}||{_first_sentence(node)}|")
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    kind = "M" if isinstance(sub, ast.AsyncFunctionDef) else "F"
                    rows.append(f"{sub.lineno}|{kind}|{sub.name}|{_sig(sub, lines)}|"
                                f"{_first_sentence(sub)}|{','.join(_calls(sub, local))}")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            kind = "M" if isinstance(node, ast.AsyncFunctionDef) else "F"
            rows.append(f"{node.lineno}|{kind}|{node.name}|{_sig(node, lines)}|"
                        f"{_first_sentence(node)}|{','.join(_calls(node, local))}")
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            tgt = node.targets[0]
            if isinstance(tgt, ast.Name) and tgt.id.isupper():
                rows.append(f"{node.lineno}|K|{tgt.id}|||")
    return "\n".join(rows)


def stats(src: str) -> dict:
    a = anchors(src)
    return {"src_bytes": len(src.encode()), "anchor_bytes": len(a.encode()),
            "src_lines": len(src.splitlines()), "anchor_lines": len(a.splitlines())}


def summary(src: str) -> str:
    """L1 一行摘要：文件结构，不含函数体。

    这是四级观察的 L1（见 pap/context.py）。必须确定性、短、不泄漏实现。
    """
    lines = len(src.splitlines())
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return f"{lines} 行"
    funcs = [n.name for n in tree.body
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    classes = [n.name for n in tree.body if isinstance(n, ast.ClassDef)]
    consts = [n.targets[0].id for n in tree.body
              if isinstance(n, ast.Assign) and len(n.targets) == 1
              and isinstance(n.targets[0], ast.Name) and n.targets[0].id.isupper()]
    parts = [f"{lines} 行"]
    if funcs:
        parts.append(f"{len(funcs)} 函数")
    if classes:
        parts.append(f"{len(classes)} 类")
    if consts:
        parts.append(f"{len(consts)} 常量")
    names = funcs + classes
    if names:
        shown = ", ".join(names[:8])
        if len(names) > 8:
            shown += f" …(+{len(names) - 8})"
        parts.append(shown)
    return " · ".join(parts)


def render(src: str) -> str:
    """给模型看的形式：表头 + 锚点表。"""
    return ("# 文件锚点（行号|类型|名字|签名|摘要|调用了谁）\n"
            "F=函数 M=async C=类 K=常量\n" + anchors(src))
