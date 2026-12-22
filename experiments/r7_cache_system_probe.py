"""r7_cache_system_probe.py —— 量 system 自身 token 数（R7 辅助）。

用极短 user 调用一次同一 system，记录 prompt_tokens 作为 system token 的近似；
配合 r7_cache_recheck.py 的 hit 计算旧文档里的“system 段命中率”。
"""
from __future__ import annotations

import json
import pathlib
import sys

_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
_EXP = pathlib.Path(__file__).resolve().parent
if str(_EXP) not in sys.path:
    sys.path.insert(0, str(_EXP))

import cache_probe as C
from pap import build_system as bs

ROOT = pathlib.Path(__file__).resolve().parent.parent


def main() -> int:
    rows = []
    for slot in ("v_lean", "v_project", "v_rich"):
        system = bs.build_system(slot).decode("utf-8")
        r = C.call(system, "只回答数字：1", max_tokens=8)
        row = {"slot": slot, "system_bytes": len(system.encode("utf-8")),
               "prompt_tokens": r["total"], "hit": r["hit"], "miss": r["miss"],
               "out": r["out"]}
        rows.append(row)
        print(row, flush=True)
    (ROOT / "experiments" / "results" / "cache_system_probe.json").write_text(
        json.dumps({"model": C.MODEL, "rows": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
