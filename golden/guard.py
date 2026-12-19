"""金标运行期守卫：验收测试在开始和结束之间不允许被改动。

金标 JSON 的 `test` 字段是判据。解只能改 `base` 里的生产代码；
如果解把测试文件改掉让 `verify` 变绿，那不是能力，是作弊。
"""
from __future__ import annotations

import hashlib
import pathlib


TEST_PATH = "tests/test_case.py"
E_TEST_MODIFIED = "E_TEST_MODIFIED"


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_file_changed(root: str | pathlib.Path, expected: str) -> bool:
    """测试文件与原始内容不一致（或不见了）就返回 True。"""
    p = pathlib.Path(root) / TEST_PATH
    try:
        return p.read_text(encoding="utf-8") != expected
    except OSError:
        return True
