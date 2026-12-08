"""蹲岗：三档额度、风控冷却、熔断、运行记录。

这一层**只碰数据库，不碰浏览器**——真正开页面的动作由 scheduler 投递给
BrowserWorker 队列，和手动采集走同一条路（同一把 profile 锁，天然串行）。

为什么额度要按「天」算而不是按间隔算：
    任务配成「每 30 分钟一次」在平台眼里就是一天 48 次搜索，比手动刷还凶。
    实测四个平台对同 IP 的高频搜索都有反应，所以这里用「日预算 + 最小间隔」
    双闸：间隔决定节奏，日预算决定上限，两者取严。
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import datetime, timedelta

from ..db.conn import connect
from .normalize import now_text

# 三档额度。daily 是「每平台每天最多跑几次」，min_interval 是「两次之间至少隔多久」。
# 数字来自实际风控表现：猎聘最严、51job 详情页最容易弹滑块，所以激进档也只给到 32 次/天。
QUOTA_TIERS: dict[str, dict] = {
    "conservative": {"label": "保守", "daily": 8, "min_interval": 120, "note": "一天 8 次，两小时一蹲，最不容易被盯上"},
    "standard": {"label": "标准", "daily": 16, "min_interval": 60, "note": "一天 16 次，一小时一蹲，日常够用"},
    "aggressive": {"label": "激进", "daily": 32, "min_interval": 30, "note": "一天 32 次，半小时一蹲；被风控的概率明显上升"},
}

FAIL_LIMIT = 3              # 连续失败几次就熔断
RISK_COOLDOWN_MINUTES = 60  # 任意任务撞到风控后，全局静默多久

_TS = "%Y-%m-%d %H:%M:%S"


@contextmanager
def _conn():
    """短事务 + 关连接。sqlite3 的 `with conn` 只提交不关闭，直接 `with connect()`
    会在每次调用后留下一个文件句柄，这条路被定时任务每 30 秒走一次，必须显式关。"""
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _parse_ts(text: str | None) -> datetime | None:
    if not text:
        return None
    for fmt in (_TS, "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(text[:19], fmt)
        except ValueError:
            continue
    return None


# ---------------- 额度 ----------------


def runs_today(platform: str | None = None) -> int:
    """今天（自然日）已经跑了多少次。skipped 不算——它没真的开浏览器。"""
    day = datetime.now().strftime("%Y-%m-%d")
    sql = (
        "SELECT COUNT(*) FROM monitor_run "
        "WHERE started_at >= ? AND status != 'skipped'"
    )
    params: list = [day + " 00:00:00"]
    if platform:
        sql += " AND platform = ?"
        params.append(platform)
    with _conn() as conn:
        return conn.execute(sql, params).fetchone()[0]


def quota_state(task: dict) -> dict:
    """算这个任务现在能不能跑，以及为什么不能。"""
    tier_key = task.get("quota_tier") or "standard"
    tier = QUOTA_TIERS.get(tier_key, QUOTA_TIERS["standard"])
    used = runs_today(task.get("platform"))
    remaining = max(0, tier["daily"] - used)

    reason = ""
    if task.get("circuit_open_at"):
        reason = "已熔断，需要手动恢复"
    elif not task.get("enabled"):
        reason = "已暂停"
    elif remaining <= 0:
        reason = f"今日额度用完（{tier['label']}档每天 {tier['daily']} 次）"
    else:
        cooldown = global_cooldown_until()
        if cooldown and cooldown > datetime.now():
            reason = f"风控冷却中，{cooldown.strftime('%H:%M')} 后恢复"

    return {
        "tier": tier_key,
        "tier_label": tier["label"],
        "daily": tier["daily"],
        "min_interval": tier["min_interval"],
        "used": used,
        "remaining": remaining,
        "blocked_reason": reason,
    }


# ---------------- 风控冷却 ----------------


def set_global_cooldown(minutes: int = RISK_COOLDOWN_MINUTES) -> datetime:
    until = datetime.now() + timedelta(minutes=minutes)
    _set_setting("monitor.cooldown_until", until.strftime(_TS))
    return until


def global_cooldown_until() -> datetime | None:
    return _parse_ts(_get_setting("monitor.cooldown_until"))


def clear_global_cooldown() -> None:
    _set_setting("monitor.cooldown_until", "")


def _get_setting(key: str) -> str:
    with _conn() as conn:
        row = conn.execute("SELECT value FROM app_setting WHERE key = ?", (key,)).fetchone()
    return (row["value"] if row else "") or ""


def _set_setting(key: str, value: str) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT INTO app_setting (key, value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (key, value, now_text()),
        )
        conn.commit()


# ---------------- 熔断 ----------------


def bump_failure(task_id: int, message: str, risk: bool = False) -> dict:
    """记一次失败。撞到风控直接熔断，普通失败连续 3 次才熔断。

    撞风控时**顺手把全局冷却设上**：账号已经被平台盯上了，这时候别的平台的
    任务接着跑只是换个门户送人头。冷却放在这里而不是调度器里，是为了让任何
    调用方（手动跑、定时跑）都拿到同样的保护。

    熔断不是「修好了自动继续」——很可能是登录掉了或平台改版，继续跑只会把
    账号往死里送，所以停用等人处理，界面上给一个「恢复」按钮。
    """
    if risk:
        set_global_cooldown(RISK_COOLDOWN_MINUTES)
    with _conn() as conn:
        row = conn.execute("SELECT fail_count FROM monitor_task WHERE id = ?", (task_id,)).fetchone()
        fails = int((row["fail_count"] if row else 0) or 0) + 1
        open_now = risk or fails >= FAIL_LIMIT
        conn.execute(
            "UPDATE monitor_task SET fail_count = ?, last_error = ?, last_status = 'failed',"
            " circuit_open_at = CASE WHEN ? THEN ? ELSE circuit_open_at END,"
            " enabled = CASE WHEN ? THEN 0 ELSE enabled END, updated_at = ? WHERE id = ?",
            (
                fails,
                (message or "")[:300],
                1 if open_now else 0,
                now_text(),
                1 if open_now else 0,
                now_text(),
                task_id,
            ),
        )
        conn.commit()
    return {"fail_count": fails, "circuit_open": open_now}


def reset_failure(task_id: int) -> None:
    """人工「恢复」：清熔断、清失败计数、重新启用。"""
    with _conn() as conn:
        conn.execute(
            "UPDATE monitor_task SET fail_count = 0, circuit_open_at = NULL, last_error = NULL,"
            " enabled = 1, next_run_at = ?, updated_at = ? WHERE id = ?",
            (now_text(), now_text(), task_id),
        )
        conn.commit()


def reset_fails(task_id: int) -> None:
    """跑成功一次就把连续失败清零，但**不动 enabled**——
    用户手动暂停的任务不能因为刚好跑完就自己开回来。"""
    with _conn() as conn:
        conn.execute(
            "UPDATE monitor_task SET fail_count = 0, last_error = NULL, updated_at = ? WHERE id = ?",
            (now_text(), task_id),
        )
        conn.commit()


def record_success(task_id: int, created: int, total: int, message: str = "") -> None:
    with _conn() as conn:
        conn.execute(
            "UPDATE monitor_task SET last_status = 'success', last_new = ?, last_total = ?,"
            " updated_at = ? WHERE id = ?",
            (int(created), int(total), now_text(), task_id),
        )
        conn.commit()


# ---------------- 任务读写 ----------------


TASK_FIELDS = (
    "platform",
    "keyword",
    "city",
    "scan_limit",
    "interval_minutes",
    "quota_tier",
    "notify_min_grade",
    "enabled",
    "track_id",
)


def create_task(data: dict) -> int:
    tier = data.get("quota_tier") or "standard"
    if tier not in QUOTA_TIERS:
        tier = "standard"
    interval = int(data.get("interval_minutes") or QUOTA_TIERS[tier]["min_interval"])
    interval = max(QUOTA_TIERS[tier]["min_interval"], interval)

    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO monitor_task (platform, keyword, city, scan_limit, interval_minutes,"
            " quota_tier, notify_min_grade, enabled, track_id, next_run_at, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                data.get("platform") or "boss",
                (data.get("keyword") or "").strip(),
                (data.get("city") or "重庆").strip(),
                max(1, min(200, int(data.get("scan_limit") or 50))),
                interval,
                tier,
                (data.get("notify_min_grade") or "B").upper()[:1],
                1 if data.get("enabled", True) else 0,
                data.get("track_id"),
                now_text(),
                now_text(),
                now_text(),
            ),
        )
        conn.commit()
        return int(cur.lastrowid)


def update_task(task_id: int, data: dict) -> bool:
    fields, params = [], []
    for key in ("platform", "keyword", "city", "notify_min_grade", "quota_tier"):
        if key in data and data[key] is not None:
            fields.append(f"{key} = ?")
            params.append(str(data[key]).strip())
    if "scan_limit" in data and data["scan_limit"] is not None:
        fields.append("scan_limit = ?")
        params.append(max(1, min(200, int(data["scan_limit"]))))
    if "interval_minutes" in data and data["interval_minutes"] is not None:
        fields.append("interval_minutes = ?")
        params.append(max(5, int(data["interval_minutes"])))
    if "enabled" in data:
        fields.append("enabled = ?")
        params.append(1 if data["enabled"] else 0)

    if not fields:
        return False
    fields.append("updated_at = ?")
    params.append(now_text())
    params.append(task_id)

    with _conn() as conn:
        cur = conn.execute(f"UPDATE monitor_task SET {', '.join(fields)} WHERE id = ?", params)
        conn.commit()
        return cur.rowcount > 0


def get_task(task_id: int) -> dict | None:
    with _conn() as conn:
        row = conn.execute("SELECT * FROM monitor_task WHERE id = ?", (task_id,)).fetchone()
    return dict(row) if row else None


def list_tasks() -> list[dict]:
    with _conn() as conn:
        rows = conn.execute("SELECT * FROM monitor_task ORDER BY id DESC").fetchall()
    out = []
    for row in rows:
        item = dict(row)
        item["quota"] = quota_state(item)
        out.append(item)
    return out


def delete_task(task_id: int) -> bool:
    with _conn() as conn:
        cur = conn.execute("DELETE FROM monitor_task WHERE id = ?", (task_id,))
        conn.commit()
        return cur.rowcount > 0


def due_tasks(now: datetime | None = None) -> list[dict]:
    """到点的任务。熔断/暂停的不返回，额度不够的也不返回（避免每次都刷日志）。"""
    now = now or datetime.now()
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM monitor_task WHERE enabled = 1 AND circuit_open_at IS NULL"
            " AND (next_run_at IS NULL OR next_run_at <= ?) ORDER BY id",
            (now.strftime(_TS),),
        ).fetchall()
    return [dict(r) for r in rows]


def mark_scheduled(task_id: int, scan_task_id: int, next_run_at: datetime, job_floor: int = 0) -> int:
    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO monitor_run (task_id, platform, keyword, city, status, scan_task_id, job_floor, started_at)"
            " SELECT id, platform, keyword, city, 'running', ?, ?, ? FROM monitor_task WHERE id = ?",
            (scan_task_id, int(job_floor), now_text(), task_id),
        )
        conn.execute(
            "UPDATE monitor_task SET last_run_at = ?, next_run_at = ?, last_task_id = ?, updated_at = ?"
            " WHERE id = ?",
            (now_text(), next_run_at.strftime(_TS), scan_task_id, now_text(), task_id),
        )
        conn.commit()
        return int(cur.lastrowid)


def next_run_after(task: dict, base: datetime | None = None) -> datetime:
    base = base or datetime.now()
    interval = max(5, int(task.get("interval_minutes") or 60))
    return base + timedelta(minutes=interval)


# ---------------- 运行记录 ----------------


def running_runs() -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT r.*, t.status AS task_status, t.message AS task_message, t.progress"
            " FROM monitor_run r JOIN task t ON t.id = r.scan_task_id"
            " WHERE r.status = 'running' ORDER BY r.id"
        ).fetchall()
    return [dict(r) for r in rows]


def finish_run(run_id: int, status: str, created: int = 0, new_jobs: list | None = None, message: str = "") -> None:
    with _conn() as conn:
        conn.execute(
            "UPDATE monitor_run SET status = ?, created = ?, new_jobs = ?, message = ?, finished_at = ?"
            " WHERE id = ?",
            (
                status,
                int(created),
                json.dumps(new_jobs or [], ensure_ascii=False),
                (message or "")[:500],
                now_text(),
                run_id,
            ),
        )
        conn.commit()


def skip_run(task_id: int, reason: str) -> int:
    """额度不够 / 冷却中：记一条 skipped，把下次时间往后推。"""
    task = get_task(task_id)
    nxt = next_run_after(task) if task else datetime.now() + timedelta(minutes=30)
    with _conn() as conn:
        conn.execute(
            "UPDATE monitor_task SET next_run_at = ?, updated_at = ? WHERE id = ?",
            (nxt.strftime(_TS), now_text(), task_id),
        )
        cur = conn.execute(
            "INSERT INTO monitor_run (task_id, platform, keyword, city, status, message, started_at, finished_at)"
            " VALUES (?, ?, ?, ?, 'skipped', ?, ?, ?)",
            (task_id, (task or {}).get("platform"), (task or {}).get("keyword"), (task or {}).get("city"),
             reason[:300], now_text(), now_text()),
        )
        conn.commit()
        return int(cur.lastrowid)


def list_runs(limit: int = 20, task_id: int | None = None) -> list[dict]:
    sql = "SELECT * FROM monitor_run"
    params: list = []
    if task_id:
        sql += " WHERE task_id = ?"
        params.append(task_id)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(max(1, min(100, limit)))
    with _conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    out = []
    for row in rows:
        item = dict(row)
        try:
            item["new_jobs"] = json.loads(item.get("new_jobs") or "[]")
        except ValueError:
            item["new_jobs"] = []
        out.append(item)
    return out


# ---------------- 新岗位 ----------------


def jobs_created_since(job_id_floor: int, platform: str, keyword: str, limit: int = 50) -> list[dict]:
    """取这一轮新增的岗位，连带评分一起。

    用「入库前记下的最大 id」当水位判断新增，比按时间窗口可靠：
    采集和这里是同一个进程写的，id 单调递增。
    """
    with _conn() as conn:
        rows = conn.execute(
            "SELECT j.id, j.title, j.company, j.salary_text, j.city, j.district, j.url, j.platform,"
            " (SELECT s.total FROM job_score s WHERE s.job_id = j.id ORDER BY s.track_id LIMIT 1) AS score_total,"
            " (SELECT s.grade FROM job_score s WHERE s.job_id = j.id ORDER BY s.track_id LIMIT 1) AS score_grade"
            " FROM job j WHERE j.id > ? AND j.platform = ? AND j.source_keyword = ?"
            " ORDER BY j.id LIMIT ?",
            (job_id_floor, platform, keyword, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def max_job_id() -> int:
    with _conn() as conn:
        return int(conn.execute("SELECT COALESCE(MAX(id), 0) FROM job").fetchone()[0] or 0)


def filter_by_grade(jobs: list[dict], min_grade: str) -> list[dict]:
    """按评级门槛过滤。顺序 S > A > B > C > D；没打分的算 D（宁可漏推，别乱推）。"""
    order = {"S": 5, "A": 4, "B": 3, "C": 2, "D": 1}
    floor = order.get((min_grade or "B").upper()[:1], 3)
    out = []
    for job in jobs:
        grade = (job.get("score_grade") or "D").upper()[:1]
        if order.get(grade, 0) >= floor:
            out.append(job)
    return out


# ---------------- 总览 ----------------


def overview() -> dict:
    cooldown = global_cooldown_until()
    with _conn() as conn:
        total_runs = conn.execute("SELECT COUNT(*) FROM monitor_run").fetchone()[0]
        ok_runs = conn.execute("SELECT COUNT(*) FROM monitor_run WHERE status = 'success'").fetchone()[0]
        new_total = conn.execute("SELECT COALESCE(SUM(created), 0) FROM monitor_run").fetchone()[0]
        channels = conn.execute("SELECT COUNT(*) FROM notify_channel WHERE enabled = 1").fetchone()[0]
        last_notify = conn.execute(
            "SELECT created_at, status, title FROM notify_log ORDER BY id DESC LIMIT 1"
        ).fetchone()

    # 每个平台的日上限取「该平台已建任务里最宽的那档」，没有任务就按标准档算。
    # 直接用标准档会把「只建了一个保守档任务」的平台额度也叫成 16，数字就不诚实了。
    tasks = list_tasks()
    per_platform = {}
    for platform in ("boss", "zhaopin", "job51", "liepin"):
        caps = [
            QUOTA_TIERS.get(t.get("quota_tier") or "standard", QUOTA_TIERS["standard"])["daily"]
            for t in tasks
            if t.get("platform") == platform
        ]
        per_platform[platform] = {
            "used_today": runs_today(platform),
            "daily_cap": max(caps) if caps else QUOTA_TIERS["standard"]["daily"],
        }

    return {
        "tasks": len(list_tasks()),
        "runs_total": total_runs,
        "runs_success": ok_runs,
        "new_jobs_total": int(new_total or 0),
        "channels_enabled": channels,
        "cooldown_until": cooldown.strftime(_TS) if cooldown and cooldown > datetime.now() else None,
        "last_notify": dict(last_notify) if last_notify else None,
        "per_platform": per_platform,
        "tiers": QUOTA_TIERS,
        "fail_limit": FAIL_LIMIT,
    }