"""一个 app.db，一张 runs 表，不做日志系统、不做监控告警。"""
from __future__ import annotations

import pathlib
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, val TEXT);

CREATE TABLE IF NOT EXISTS runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts INTEGER NOT NULL,
  intent TEXT, mandate_id TEXT,
  tokens_in INTEGER DEFAULT 0, tokens_out INTEGER DEFAULT 0,
  hit_rate REAL DEFAULT 0, verify TEXT, drift INTEGER DEFAULT 0,
  note TEXT, rejected INTEGER DEFAULT 0, slot TEXT, model TEXT,
  kind TEXT DEFAULT 'exec'
);

CREATE TABLE IF NOT EXISTS tests(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts INTEGER NOT NULL, node TEXT, verdict TEXT,
  informative INTEGER DEFAULT 0, step INTEGER DEFAULT 0, run_id INTEGER,
  -- T18：测试时目标文件的 hash。没有它，ROI 低分不清两种相反原因：
  --   代码在改但测试没反应（测试无效，该报警）
  --   代码没改，重复测同一个东西（正常，不该报警）
  code_hash TEXT
);

CREATE TABLE IF NOT EXISTS ledger_moves(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts INTEGER NOT NULL, step INTEGER, detail TEXT
);

CREATE TABLE IF NOT EXISTS subs(
  thread_id TEXT NOT NULL, worker_id TEXT NOT NULL,
  PRIMARY KEY(thread_id, worker_id)
);

CREATE TABLE IF NOT EXISTS dedup(key TEXT PRIMARY KEY, ts INTEGER NOT NULL);

CREATE TABLE IF NOT EXISTS claims(
  id TEXT PRIMARY KEY, ts INTEGER NOT NULL, step INTEGER NOT NULL,
  kind TEXT, claim TEXT,
  evidence TEXT, files TEXT, hash TEXT,
  ttl_steps INTEGER DEFAULT 8, status TEXT DEFAULT 'UNBACKED',
  last_verified INTEGER
);

CREATE TABLE IF NOT EXISTS progress(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL,
  sha TEXT, bytes INTEGER, body TEXT
);

CREATE TABLE IF NOT EXISTS inbox(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL,
  mandate_id TEXT, note TEXT, delta TEXT, risk TEXT,
  decision TEXT, reason TEXT
);
"""


def connect(path: str | pathlib.Path = "app.db") -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    _migrate(conn)
    return conn


#: 老库缺的列 → 建表语句里已加，但已存在的库要靠 ALTER 补
MIGRATIONS = (
    ("tests", "code_hash", "TEXT"),
)


def _migrate(conn: sqlite3.Connection) -> None:
    """给已存在的库补列。`CREATE TABLE IF NOT EXISTS` 不会改已有表。

    SQLite 加列是 O(1) 的元数据操作，不需要重建表。
    旧行的 code_hash 是 NULL —— 那正好表示「这行没有记录 hash」，
    不能拿 NULL 当「hash 没变」（那是两回事，见 ledger.code_changing）。
    """
    for table, col, typ in MIGRATIONS:
        cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        if col not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
    conn.commit()


def step(conn: sqlite3.Connection) -> int:
    """单调步数计数器。用于 ttl_steps / 收敛窗口；不落 wall clock 语义。"""
    cur = conn.execute("SELECT val FROM meta WHERE key='step'").fetchone()
    return int(cur["val"]) if cur else 0


def bump(conn: sqlite3.Connection, n: int = 1) -> int:
    """原子自增。并发下用 SELECT+UPSERT 会丢更新（实测 40 次 bump 只记到 23），
    ttl_steps 又依赖这个计数，所以改成库内原子 UPDATE + 立即事务。"""
    conn.execute("INSERT OR IGNORE INTO meta(key,val) VALUES('step','0')")
    # 单条 UPDATE 由库内写锁保证原子；不要自己 BEGIN（sqlite3 已在 DML 前隐式开启事务）
    conn.execute("UPDATE meta SET val = CAST(val AS INTEGER) + ? WHERE key='step'", (n,))
    conn.commit()
    return step(conn)
