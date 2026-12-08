"""数据库备份。

为什么不用 `shutil.copy`：库开着 WAL，主文件随时可能落后于 `-wal` 文件，
直接拷 `.db` 有可能拷到一个「少了最近几百条写入」的残缺快照，而且看不出来。
这里用 sqlite3 自带的在线备份 API（`Connection.backup`），它在事务边界上做
页级拷贝，库在用着也能拿到一致的快照。

保留策略：只留最近 7 份。理由是这库是你几个月求职记录的全部身家，
但每天一份也不该无限长——真出了系统性问题，7 天足够发现。
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from .. import config
from ..db.conn import connect

KEEP = 7
PREFIX = "zeqi-"
SUFFIX = ".db"
LAST_KEY = "backup.last_at"


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def list_backups() -> list[dict]:
    config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    paths = sorted(
        config.BACKUP_DIR.glob(f"{PREFIX}*{SUFFIX}"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    items = []
    for path in paths:
        stat = path.stat()
        items.append(
            {
                "name": path.name,
                "size": stat.st_size,
                "created_at": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            }
        )
    return items


def _free_name() -> Path:
    """同一秒内点两次「立即备份」不能互相覆盖——静默丢一份备份是最恶心的事，
    所以撞名了就加序号。"""
    base = config.BACKUP_DIR / f"{PREFIX}{_stamp()}{SUFFIX}"
    if not base.exists():
        return base
    for index in range(2, 100):
        candidate = config.BACKUP_DIR / f"{PREFIX}{_stamp()}-{index}{SUFFIX}"
        if not candidate.exists():
            return candidate
    return config.BACKUP_DIR / f"{PREFIX}{_stamp()}-{datetime.now().microsecond}{SUFFIX}"


def run_backup(reason: str = "manual") -> dict:
    """备份一次，返回新文件信息。失败直接抛——备份失败必须让人看见。"""
    config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    target = _free_name()

    src = sqlite3.connect(str(config.DB_PATH), timeout=15)
    try:
        dst = sqlite3.connect(str(target))
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()

    removed = prune(protect=target)
    _set_last(reason)
    return {
        "name": target.name,
        "size": target.stat().st_size,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "removed": removed,
        "reason": reason,
    }


def prune(keep: int = KEEP, protect: Path | None = None) -> list[str]:
    """按修改时间留最新的几份，并把刚做好的那份排除在外。

    不能按文件名排序：同一秒内的备份会带 `-2`、`-3` 后缀，字符串比较会把
    「-2」排到「.db」前面，结果把刚做的备份当成最旧的删掉。
    """
    paths = sorted(
        config.BACKUP_DIR.glob(f"{PREFIX}*{SUFFIX}"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    kept = 0
    removed = []
    for path in paths:
        if protect is not None and path == protect:
            kept += 1
            continue
        if kept < keep:
            kept += 1
            continue
        try:
            path.unlink()
            removed.append(path.name)
        except OSError:
            pass  # 文件被占用就先留着，下次再删
    return removed


def _set_last(reason: str) -> None:
    conn = connect()
    try:
        conn.execute(
            "INSERT INTO app_setting (key, value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (LAST_KEY, f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}|{reason}",
             datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )
        conn.commit()
    finally:
        conn.close()


def last_backup() -> dict | None:
    conn = connect()
    try:
        row = conn.execute("SELECT value FROM app_setting WHERE key = ?", (LAST_KEY,)).fetchone()
    finally:
        conn.close()
    if not row or not row["value"]:
        return None
    text = row["value"]
    at, _, reason = text.partition("|")
    return {"at": at, "reason": reason or "manual"}


def is_stale(hours: int = 20) -> bool:
    """超过 20 小时没备份就算该备份了。

    用 20 而不是 24：每天 03:00 的定时任务如果那天机器关着，当天开机要能补上，
    20 小时的窗口能让「昨天晚上跑过 → 今天下午开机」不重复备份，
    又能让「前天跑过 → 今天上午开机」补上。
    """
    last = last_backup()
    if not last:
        return True
    try:
        at = datetime.strptime(last["at"], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return True
    return datetime.now() - at > timedelta(hours=hours)


def backup_if_stale() -> dict | None:
    if not is_stale():
        return None
    return run_backup(reason="auto")


def ensure_daily() -> None:
    """调度器每天调一次；也用于启动时补漏。"""
    result = backup_if_stale()
    if result:
        print(f"[backup] 已备份 {result['name']}（{result['size'] // 1024} KB）")


def restore_hint() -> str:
    """把「怎么恢复」写在界面上，比写在文档里有用——出事的时候没人翻文档。"""
    return (
        "恢复方法：先停服务（关掉黑窗口），把 data/backups/ 里想恢复的那份改名成 zeqi.db，"
        "覆盖掉 data/zeqi.db（连同 zeqi.db-wal、zeqi.db-shm 一起删掉），再启动。"
    )


def db_size() -> int:
    total = 0
    for suffix in ("", "-wal"):
        path = Path(str(config.DB_PATH) + suffix)
        if path.exists():
            total += path.stat().st_size
    return total