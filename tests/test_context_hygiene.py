"""内部状态不许漏进模型上下文。

三处静默缺陷的同一类根因：链路上把「键」当「值」、把「内部状态」当「观测目标」。
这组测试锁死这件事，防止第四次。
"""
import pathlib

from pap import runner

IR = {"intent": "mutate", "scope": {"paths": ["src/a.py"]},
      "mandate": {"id": "mnt_t", "intent": "mutate", "risk": "L1", "ttl": 900,
                  "scope": {"paths": ["src/a.py"]}}}


def _ws(t):
    (t / "src").mkdir()
    (t / "src/a.py").write_text("def stack(p, c):\n    return p\n", encoding="utf-8")
    (t / "tests").mkdir()
    (t / "tests/test_a.py").write_text(
        "import sys,pathlib\n"
        "sys.path.insert(0,str(pathlib.Path(__file__).parent.parent/'src'))\n"
        "from a import stack\ndef test_t():\n    assert stack(1,[]) == 1\n",
        encoding="utf-8")
    return t


def test_obs_has_no_internal_keys(tmp_path):
    """obs= 里只能有真实目标，不能有 __same__ / __error__ / __refuse__。"""
    seen = []

    def call(_s, u, _m):
        seen.append(u)
        return {"text": "=== META ===\ns: need\nconf: 0.5\nnext: ME\nintent: mutate\n"
                        "tokens_used: 1 / 400\nverify: NOT_RUN(0)\nartifacts: []\n"
                        "=== DELTA ===\n- need: observe src/a.py\n=== NOTE ===\n看\n"}

    root = _ws(tmp_path)
    runner.drive(root=root, task="改 src/a.py 的 stack", ir=IR, mandate=IR["mandate"],
                 slot="v_lean", call=call, test_path="tests/test_a.py", max_turns=4)
    # 至少有一次 user 里带了 obs=
    obs_lines = [ln for u in seen for ln in u.splitlines() if ln.startswith("obs=")]
    assert obs_lines, "没有出现 obs= 行"
    for ln in obs_lines:
        assert "__same__" not in ln
        assert "__error__" not in ln
        assert "__refuse__" not in ln


def test_delta_carries_body_not_key(tmp_path):
    """delta= 里必须是文件正文，不能只是路径名。"""
    seen = []

    def call(_s, u, _m):
        seen.append(u)
        return {"text": "=== META ===\ns: need\nconf: 0.5\nnext: ME\nintent: mutate\n"
                        "tokens_used: 1 / 400\nverify: NOT_RUN(0)\nartifacts: []\n"
                        "=== DELTA ===\n- need: observe src/a.py\n=== NOTE ===\n看\n"}

    root = _ws(tmp_path)
    runner.drive(root=root, task="改 src/a.py 的 stack", ir=IR, mandate=IR["mandate"],
                 slot="v_simple", call=call, test_path="tests/test_a.py", max_turns=4)
    delta_lines = [ln for u in seen for ln in u.splitlines() if ln.startswith("delta=")]
    assert delta_lines, "没有出现 delta= 行"
    # 至少有一行里含源码关键字（证明传的是正文不是路径）
    joined = "\n".join(delta_lines)
    assert "def stack" in joined or "return" in joined, \
        f"delta 只传了键没有正文：{delta_lines[:2]}"


def test_retry_carries_error_reason(tmp_path):
    """ERR-010：bad_source 被拦的原因必须经 `error=` 回填给模型。

    只告诉它「重试」而不说「为什么」时，模型会在同一个坑里盲猜 ——
    实测同一个坑重试 5 次。这里第一轮故意改签名（未要求），触发
    bad_source_retry；断言下一轮的 user 里带着具体原因。
    """
    seen: list[str] = []

    def env(code: str) -> str:
        return ("=== META ===\ns: ok\nconf: 0.9\nnext: ME\nintent: mutate\n"
                "tokens_used: 10 / 400\nverify: NOT_RUN(0)\nartifacts: []\n"
                "=== DELTA ===\n- mut: src/a.py#/stack\n=== NOTE ===\nx\n"
                f"```python\n{code}\n```\n")

    bad = env("def stack(p, c, extra=1):\n    return p\n")
    good = env("def stack(p, c):\n    return p\n")

    def call(_s, u, _m):
        seen.append(u)
        return {"text": bad if len(seen) == 1 else good}

    root = _ws(tmp_path)
    # 让起始状态必然失败：否则 bad_source 之后直接 verify 就能 PASS，
    # 不会进入下一轮，也就看不到 error= 回填。
    (root / "src/a.py").write_text("def stack(p, c):\n    return p - 1\n", encoding="utf-8")
    res = runner.drive(root=root, task="改 src/a.py 的 stack", ir=IR,
                       mandate=IR["mandate"], slot="v_lean", call=call,
                       test_path="tests/test_a.py", max_turns=3)
    kinds = [t.kind for t in res.turns]
    assert "bad_source_retry" in kinds, kinds
    later = "\n".join(seen[1:])
    assert "error=" in later, "重试轮没有回填失败原因"
    assert "签名" in later, "回填里没有具体原因（只说了失败不够）"
