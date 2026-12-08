"""通知渠道：飞书自定义机器人 / Bark。

只用标准库（urllib），不引第三方 SDK——本项目就两个渠道，多一个依赖不值当。
发送失败**不抛异常**：通知只是「锦上添花」，抓到了岗位才是正事，
推送挂了要把原因写进 notify_log 让你能在界面上看见，而不是把整轮采集搞崩。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from datetime import datetime

from ..db.conn import connect
from .normalize import now_text

TIMEOUT = 8


@contextmanager
def _tx():
    """和 store._tx 一样：短事务并显式关连接（`with connect()` 只提交不关）。"""
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

KINDS = {
    "feishu": {"label": "飞书机器人", "hint": "群设置 → 添加机器人 → 自定义机器人，复制 Webhook 地址"},
    "bark": {"label": "Bark（iOS）", "hint": "Bark App 首页给出的地址，形如 https://api.day.app/你的key"},
    "webhook": {"label": "自定义 Webhook", "hint": "接收 POST JSON：{title, body, jobs}"},
}


def build_payload(kind: str, config: dict, title: str, body: str, jobs: list | None = None) -> tuple[str, str, bytes | None]:
    """把消息整理成「(method, url, body)」，纯函数，方便离线自测。"""
    jobs = jobs or []
    if kind == "feishu":
        url = (config.get("webhook") or "").strip()
        payload = {"msg_type": "text", "content": {"text": f"{title}\n{body}"}}
        return "POST", url, json.dumps(payload, ensure_ascii=False).encode("utf-8")

    if kind == "bark":
        base = (config.get("url") or config.get("webhook") or "").strip().rstrip("/")
        # 用户可能给 https://api.day.app/{key} 也可能给完整 push 地址
        url = base if base.endswith("/push") else f"{base}/push"
        payload = {"title": title, "body": body, "group": "蹲岗", "level": "active"}
        return "POST", url, json.dumps(payload, ensure_ascii=False).encode("utf-8")

    if kind == "webhook":
        url = (config.get("webhook") or config.get("url") or "").strip()
        payload = {"title": title, "body": body, "jobs": jobs}
        return "POST", url, json.dumps(payload, ensure_ascii=False).encode("utf-8")

    raise ValueError(f"不支持的通知渠道：{kind}")


def send(kind: str, config: dict, title: str, body: str, jobs: list | None = None) -> tuple[bool, str]:
    """真的发一次，返回 (是否成功, 说明)。"""
    try:
        method, url, data = build_payload(kind, config, title, body, jobs)
    except ValueError as exc:
        return False, str(exc)
    if not url:
        return False, "渠道配置里没有地址"

    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json; charset=utf-8")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", "ignore")[:300]
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "ignore")[:200]
        except Exception:  # noqa: BLE001
            pass
        return False, f"HTTP {exc.code} {detail}"
    except Exception as exc:  # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}"

    # 飞书和 Bark 都会用 200 + 业务码表示失败，不能只看状态码
    try:
        payload = json.loads(raw) if raw.strip().startswith("{") else {}
    except ValueError:
        payload = {}

    if kind == "feishu":
        code = payload.get("code", payload.get("StatusCode", 0))
        if code not in (0, None):
            return False, f"飞书返回 {code}：{payload.get('msg') or raw}"
    elif kind == "bark":
        if payload.get("code") not in (200, None):
            return False, f"Bark 返回 {payload.get('code')}：{payload.get('message') or raw}"

    return True, raw[:200] or "ok"


# ---------------- 渠道读写 ----------------


def list_channels() -> list[dict]:
    with _tx() as conn:
        rows = conn.execute("SELECT * FROM notify_channel ORDER BY id").fetchall()
    out = []
    for row in rows:
        item = dict(row)
        try:
            item["config"] = json.loads(item.get("config") or "{}")
        except ValueError:
            item["config"] = {}
        out.append(item)
    return out


def enabled_channels() -> list[dict]:
    return [c for c in list_channels() if c.get("enabled")]


def save_channel(data: dict, channel_id: int | None = None) -> int:
    kind = (data.get("kind") or "feishu").strip()
    if kind not in KINDS:
        raise ValueError(f"不支持的通知渠道：{kind}")
    name = (data.get("name") or KINDS[kind]["label"]).strip()
    config = data.get("config") or {}
    if isinstance(config, str):
        config = json.loads(config or "{}")

    with _tx() as conn:
        if channel_id:
            conn.execute(
                "UPDATE notify_channel SET kind = ?, name = ?, config = ?, enabled = ? WHERE id = ?",
                (kind, name, json.dumps(config, ensure_ascii=False), 1 if data.get("enabled", True) else 0, channel_id),
            )
            conn.commit()
            return int(channel_id)
        cur = conn.execute(
            "INSERT INTO notify_channel (kind, name, config, enabled, created_at) VALUES (?, ?, ?, ?, ?)",
            (kind, name, json.dumps(config, ensure_ascii=False), 1 if data.get("enabled", True) else 0, now_text()),
        )
        conn.commit()
        return int(cur.lastrowid)


def get_channel(channel_id: int) -> dict | None:
    with _tx() as conn:
        row = conn.execute("SELECT * FROM notify_channel WHERE id = ?", (channel_id,)).fetchone()
    if not row:
        return None
    item = dict(row)
    try:
        item["config"] = json.loads(item.get("config") or "{}")
    except ValueError:
        item["config"] = {}
    return item


def delete_channel(channel_id: int) -> bool:
    with _tx() as conn:
        cur = conn.execute("DELETE FROM notify_channel WHERE id = ?", (channel_id,))
        conn.commit()
        return cur.rowcount > 0


# ---------------- 发送与流水 ----------------


def log_notify(channel: dict, title: str, body: str, ok: bool, message: str) -> None:
    with _tx() as conn:
        conn.execute(
            "INSERT INTO notify_log (channel_id, kind, title, body, status, error, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                channel.get("id"),
                channel.get("kind"),
                title[:200],
                body[:2000],
                "success" if ok else "failed",
                "" if ok else (message or "")[:300],
                now_text(),
            ),
        )
        conn.execute(
            "UPDATE notify_channel SET last_sent_at = ?, last_error = ? WHERE id = ?",
            (now_text() if ok else None, "" if ok else (message or "")[:300], channel.get("id")),
        )
        conn.commit()


def notify_all(title: str, body: str, jobs: list | None = None) -> list[dict]:
    """往所有启用的渠道推一条，返回每家的结果。"""
    results = []
    for channel in enabled_channels():
        ok, message = send(channel.get("kind") or "", channel.get("config") or {}, title, body, jobs)
        log_notify(channel, title, body, ok, message)
        results.append({"channel_id": channel.get("id"), "kind": channel.get("kind"), "ok": ok, "message": message})
    return results


def list_logs(limit: int = 20) -> list[dict]:
    with _tx() as conn:
        rows = conn.execute(
            "SELECT * FROM notify_log ORDER BY id DESC LIMIT ?", (max(1, min(100, limit)),)
        ).fetchall()
    return [dict(r) for r in rows]


def format_jobs_message(jobs: list[dict], keyword: str, city: str, platform_label: str) -> tuple[str, str]:
    """把新岗位拼成一条人话消息。"""
    if not jobs:
        return "", ""
    head = f"蹲岗：{keyword or '岗位'} · {city} · {platform_label}"
    title = f"{len(jobs)} 个新岗位｜{keyword or '岗位'}·{city}"
    lines = [head, ""]
    for job in jobs[:10]:
        grade = job.get("score_grade") or "-"
        total = job.get("score_total")
        score = f"{total:.0f}" if isinstance(total, (int, float)) else "—"
        salary = job.get("salary_text") or "面议"
        lines.append(f"[{grade} {score}] {job.get('title')} · {job.get('company')} · {salary}")
    if len(jobs) > 10:
        lines.append(f"…… 还有 {len(jobs) - 10} 个，回工作台看")
    lines.append("")
    lines.append(f"时间：{datetime.now().strftime('%m-%d %H:%M')}")
    return title, "\n".join(lines)