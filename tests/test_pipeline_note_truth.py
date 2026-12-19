"""ERR-001：信封的 NOTE 必须是这一轮 verify 的结果，不能是写死的漂亮话。

原 bug：verify=FAIL(E1)，NOTE 却写「测试全绿」。
这里用假模型让 pipeline 走一次真实运行路径（结果必然是 FAIL），
直接查账本里这一轮 exec 记录的 verify/note 是否来自同一轮结果。
"""
from __future__ import annotations

from pap import pipeline, store


def test_pipeline_note_carries_verdict_not_wishful_success(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "ROOT", tmp_path)
    monkeypatch.setattr(pipeline, "WS", tmp_path / "demo_ws")
    # run.sh 里 export 了 PAP_DB=demo.db；本测试要查自己隔离库里的行
    monkeypatch.delenv("PAP_DB", raising=False)

    def fake_call(*_a, **_k):
        # 不合法信封：runner 重试一次后以 FAIL(E_UNPARSABLE) 收尾
        return {"text": "not an envelope", "tokens_in": 3, "tokens_out": 4}

    monkeypatch.setattr(pipeline.llm, "call", fake_call)

    rc = pipeline.run_once(quiet=True, model="deepseek-flash")
    assert rc == 0

    conn = store.connect(tmp_path / "app.db")
    try:
        row = conn.execute(
            "SELECT verify, note FROM runs WHERE kind='exec'").fetchone()
    finally:
        conn.close()
    assert row, "没有 exec 记账行"
    assert row["verify"].startswith("FAIL"), row["verify"]
    assert row["verify"] in row["note"], (
        f"NOTE 不是来自本轮 verify：verify={row['verify']} note={row['note']}")
    assert "全绿" not in row["note"], "verify 失败时 NOTE 里不许说测试全绿"
