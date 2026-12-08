"""SQLite 连接管理。

单用户单进程，用 Flask 的 g 做请求级连接；写操作靠 WAL + 短事务串行，
不引入连接池，也不引入 ORM。
"""

import sqlite3

from flask import g

from .. import config


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH, timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def get_conn() -> sqlite3.Connection:
    if "db" not in g:
        g.db = connect()
    return g.db


def close_conn(exc=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query_all(sql: str, params: tuple = ()) -> list[dict]:
    rows = get_conn().execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def query_one(sql: str, params: tuple = ()) -> dict | None:
    row = get_conn().execute(sql, params).fetchone()
    return dict(row) if row else None


def scalar(sql: str, params: tuple = (), default=0):
    row = get_conn().execute(sql, params).fetchone()
    if not row or row[0] is None:
        return default
    return row[0]