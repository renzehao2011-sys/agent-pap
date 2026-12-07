"""Heavy 线的训练：接口定义 + 现状说明。

## 这个目录为什么基本是空的

训练需要 GPU（3B QLoRA 单张 24G 起），而本项目的**绝大多数使用者是 Light 线用户**
—— 他们只需要 `pip install` 然后跑任务。

`docs/TWO_LINES.md` 的结论：训练是 S6 阶段，前置条件是「有轨迹库」。
现在没有，所以这里只放**接口和判据**，不放实现。

## 接口契约（将来实现时不许改这三条）

```python
class Trainer:
    def prepare(self, trajectories: list[dict]) -> list[dict]: ...
    def train(self, data: list[dict], out_dir: Path) -> Path: ...
    def evaluate(self, model_dir: Path, cases: list[dict]) -> dict: ...
```

三条约束：

1. **产出必须是 OpenAI 兼容的模型目录** —— Light 线通过 `PAP_BASE_URL` 指过去，
   不依赖任何 Heavy 代码。这条保证「删掉 heavy/  Light 照样跑」。
2. **训练数据格式与 `golden/cases/*.json` 同构**（`task` / `base` / `test`），
   不另造一套 schema。理由同上：交界处只有文件。
3. **必须在 `contract` 里登记产物的 `light_version`** —— 训出来的模型是为哪个
   Light 版本训的，版本一变就必须重训。

## 为什么现在不做

| 前置条件 | 现状 |
|---|---|
| 轨迹库（成功的多步执行记录） | 没有。`golden/` 是单轮补丁任务，不含多步轨迹 |
| 评测集（千条级） | 26 条，不够算泛化 |
| GPU | 本机没有 |

**没有轨迹就训不出「会执行」的模型，只能训出「会写代码」的，而后者对 Light 线没有增量。**

## 现在能做的一步

`heavy/eval/batch.py` 能批量跑金标并落盘结果 —— 这些结果本身就是**最原始的轨迹**：
每条有任务、改了哪个函数、测试结果。积累够多之后，`prepare()` 从里面抽。

所以：**先攒 eval 数据，再谈训练。**
"""
from __future__ import annotations

import pathlib
from typing import Any, Protocol


class Trainer(Protocol):
    """将来实现时必须满足的接口。"""

    def prepare(self, trajectories: list[dict]) -> list[dict]:
        """把 eval 结果转成训练样本。"""
        ...

    def train(self, data: list[dict], out_dir: pathlib.Path) -> pathlib.Path:
        """训练，返回模型目录（必须是 OpenAI 兼容格式）。"""
        ...

    def evaluate(self, model_dir: pathlib.Path, cases: list[dict]) -> dict[str, Any]:
        """在给定金标上评测，返回与 heavy.eval.batch.report 同构的 dict。"""
        ...


#: 现状记录，供 `--status` 打印
STATUS = {
    "implemented": False,
    "blocked_by": [
        "轨迹库：golden/ 是单轮补丁任务，不含多步执行轨迹",
        "评测集：26 条，不够算泛化",
        "硬件：本机无 GPU",
    ],
    "next_step": "先积累 heavy/eval 的批量结果，够了再实现 prepare()",
}


def status() -> str:
    lines = ["Heavy 训练线：未实现", ""]
    lines.append("阻塞项：")
    for b in STATUS["blocked_by"]:
        lines.append(f"  - {b}")
    lines.append("")
    lines.append(f"下一步：{STATUS['next_step']}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(status())
