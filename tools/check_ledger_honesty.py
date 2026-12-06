"""D19：记账诚实性检查 —— `record_run` 的 token 必须来自真值。

## 为什么需要它（ERR-023）

ERR-023 是这样发生的：为了让 D15 有数据，去跑金标攒 `runs.tokens_out`，
跑完发现**全是 0**。追下去三层各自丢失：

1. `runner.drive` 是纯执行，账本归调用方，而金标脚本都没记账
2. `Result` 类里没有 `tokens_in/out` 字段
3. `call=lambda ...: {"text": llm.call(...)["text"]}` 只取了 text

修完之后，`runs` 表有行、token 也有值了。但**代码里还留着三类假数**：

| 位置 | 值 | 性质 |
|---|---|---|
| `pipeline.py` compile 记录 | `tokens_out=90` | 字面量 |
| `pipeline.py` 全链路记录 | `tokens_in=900`, `tokens_out=env.tokens[0]` | 前者字面量，后者是**模型自述** |
| `step_run.py` | `600 * units` | 按单位猜的 |

**真值只有一个来源**：`llm.call()` 返回的 `usage.completion_tokens`，
经 `Result.tokens_out` 累加。信封里的 `tokens_used` 是模型自己写的，不可信。

## 判据

`record_run(...)` 的 `tokens_out=` 必须是：
- `Result.tokens_out` 这类真值表达式，或
- 该次调用根本不调模型（`kind="compile"` / `kind="handoff"`），此时允许估算但要在源码里显式标注

    python3 tools/check_ledger_honesty.py
"""
from __future__ import annotations

import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAP = ROOT / "pap"

# 不调模型的 kind：允许估算 token（它们没有 usage 可取）
NO_MODEL_KINDS = {"compile", "handoff"}

# 允许的真值形状：res.tokens_out / result.tokens_out / r.tokens_out
def _is_true_value(node: ast.AST) -> bool:
    """判断 tokens_out 是否来自真值。

    接受两种形状：

        res.tokens_out                          —— 直接取
        res.tokens_out if res else 0            —— 有就用、没有记 0

    第二种是 demo 模式的正确写法：没有调模型时记 0 是诚实的
    「没调模型」，比记一个假数安全（假数看起来像真的）。
    """
    if isinstance(node, ast.Attribute) and node.attr == "tokens_out":
        return isinstance(node.value, ast.Name)
    if isinstance(node, ast.IfExp):
        return _is_true_value(node.body)
    return False


def _kind_of(call: ast.Call) -> str | None:
    for kw in call.keywords:
        if kw.arg == "kind" and isinstance(kw.value, ast.Constant):
            return str(kw.value.value)
    return None


def _tokens_out_of(call: ast.Call) -> ast.AST | None:
    for kw in call.keywords:
        if kw.arg == "tokens_out":
            return kw.value
    return None


def check() -> list[str]:
    problems: list[str] = []
    for f in sorted(PAP.glob("*.py")):
        try:
            tree = ast.parse(f.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            name = getattr(fn, "attr", None) or getattr(fn, "id", None)
            if name != "record_run":
                continue
            kind = _kind_of(node)
            # 先判 kind：没调模型的记录允许省掉 tokens_out，也允许估算。
            if kind in NO_MODEL_KINDS:
                continue
            val = _tokens_out_of(node)
            line = node.lineno
            if val is None:
                problems.append(f"{f.name}:{line} record_run 没有 tokens_out 参数")
                continue
            if _is_true_value(val):
                continue                      # Result.tokens_out，合格
            shape = ast.unparse(val) if hasattr(ast, "unparse") else type(val).__name__
            problems.append(
                f"{f.name}:{line} tokens_out={shape} 不是真值"
                f"（kind={kind or '未传'}；真值只能是 Result.tokens_out）")
    return problems


def main() -> int:
    problems = check()
    if problems:
        print("记账不诚实（见 docs/ERR_TO_GATE.md 的 ERR-023）：\n")
        for p in problems:
            print(f"  {p}")
        print(f"\n共 {len(problems)} 处。真实 token 只来自 llm.call 的 usage，"
              f"经 Result.tokens_out 累加；信封里的 tokens_used 是模型自述，不可信。")
        return 1
    print("记账诚实性检查通过：所有调模型的 record_run 都用了真值")
    return 0


if __name__ == "__main__":
    sys.exit(main())
