"""系统状态：健康检查、版本信息、数据库表清单。

M0 阶段它是前端唯一依赖的真实接口，用来证明「前端 → Flask → SQLite」这条链是通的。
"""

import platform
import sqlite3
import sys

from flask import Blueprint

from .. import config
from ..common.response import fail, ok
from ..db.conn import get_conn
from ..engine import backup as backup_engine

bp = Blueprint("system", __name__)


@bp.get("/health")
def health():
    db_ok, db_error, table_count = True, None, 0
    try:
        conn = get_conn()
        table_count = conn.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchone()[0]
    except sqlite3.Error as exc:
        db_ok, db_error = False, str(exc)

    return ok(
        {
            "status": "ok" if db_ok else "degraded",
            "app": config.APP_NAME,
            "version": config.APP_VERSION,
            "python": sys.version.split()[0],
            "system": f"{platform.system()} {platform.release()}",
            "db": {"ok": db_ok, "path": str(config.DB_PATH), "tables": table_count, "error": db_error},
            "frontend_built": (config.FRONT_DIST / "index.html").is_file(),
        }
    )


@bp.get("/info")
def info():
    conn = get_conn()
    versions = [r[0] for r in conn.execute("SELECT version FROM schema_version ORDER BY version")]
    tables = [
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]
    return ok(
        {
            "app": config.APP_NAME,
            "version": config.APP_VERSION,
            "migrations": versions,
            "tables": tables,
            "data_dir": str(config.DATA_DIR),
        }
    )


@bp.get("/backups")
def list_backups():
    return ok(
        {
            "items": backup_engine.list_backups(),
            "last": backup_engine.last_backup(),
            "stale": backup_engine.is_stale(),
            "keep": backup_engine.KEEP,
            "db_size": backup_engine.db_size(),
            "dir": str(config.BACKUP_DIR),
            "hint": backup_engine.restore_hint(),
        }
    )


@bp.post("/backup")
def run_backup():
    try:
        result = backup_engine.run_backup(reason="manual")
    except Exception as exc:  # noqa: BLE001
        # 备份失败要明确报错，不能悄悄过去——这是唯一一份数据保险
        return fail(f"备份失败：{exc}")
    return ok(result)