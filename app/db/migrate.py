"""极简迁移：按文件名顺序执行 migrations/*.sql，已执行的记进 schema_version。

不引 Alembic——表结构变化不需要回滚能力，只需要「不重复执行」。
"""

import sqlite3
from datetime import datetime

from .. import config
from .conn import connect


def upgrade() -> list[str]:
    config.ensure_dirs()
    conn = connect()
    applied: list[str] = []
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_version ("
            "  version TEXT PRIMARY KEY,"
            "  applied_at TEXT NOT NULL"
            ")"
        )
        conn.commit()

        done = {r[0] for r in conn.execute("SELECT version FROM schema_version")}

        for path in sorted(config.MIGRATIONS_DIR.glob("*.sql")):
            version = path.stem
            if version in done:
                continue
            sql = path.read_text(encoding="utf-8")
            conn.executescript(sql)
            conn.execute(
                "INSERT INTO schema_version (version, applied_at) VALUES (?, ?)",
                (version, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            )
            conn.commit()
            applied.append(version)
    finally:
        conn.close()
    return applied


def current_versions() -> list[str]:
    conn = connect()
    try:
        return [r[0] for r in conn.execute("SELECT version FROM schema_version ORDER BY version")]
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()