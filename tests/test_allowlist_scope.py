"""Per-task allowlist must stay explicit and still obey the denylist."""
from __future__ import annotations

import pytest

from pap import executor


def test_worker_uses_mandate_allowlist(tmp_path):
    target = tmp_path / "experiments" / "tool.py"
    target.parent.mkdir()
    target.write_text("def f():\n    return 1\n", encoding="utf-8")
    worker = executor.Worker(tmp_path, {"allowlist": ["experiments/*.py"]})
    assert worker.act("experiments/tool.py", "def f():\n    return 2\n",
                      dry_run=True)["diff"]
    denied = executor.Worker(tmp_path, {"allowlist": ["src/*.py"]})
    with pytest.raises(PermissionError):
        denied.act("experiments/tool.py", "x", dry_run=True)


def test_denylist_wins_over_explicit_wildcard(tmp_path):
    env = tmp_path / ".env"
    env.write_text("PAP_API_KEY=secret\n", encoding="utf-8")
    worker = executor.Worker(tmp_path, {"allowlist": ["**"]})
    with pytest.raises(PermissionError):
        worker.act(".env", "x", dry_run=True)
