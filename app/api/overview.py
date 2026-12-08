"""总览页数据。"""

from flask import Blueprint

from ..common.response import ok
from ..db.conn import query_one, scalar
from ..collectors.registry import platforms as registered_platforms

bp = Blueprint("overview", __name__)

# 平台 key 必须和采集器 registry / task.platform 完全一致，否则状态永远查不到。
# 这里曾把智联写成 "zhilian"，而实际任务记的是 "zhaopin"，结果登录成功也一直显示未接入。
PLATFORMS = [
    {"key": "boss", "name": "Boss直聘"},
    {"key": "zhaopin", "name": "智联招聘"},
    {"key": "liepin", "name": "猎聘"},
    {"key": "job51", "name": "前程无忧"},
]


@bp.get("/overview")
def overview():
    jobs_total = scalar("SELECT COUNT(*) FROM job")
    jobs_active = scalar("SELECT COUNT(*) FROM job WHERE is_active = 1")
    jobs_today = scalar("SELECT COUNT(*) FROM job WHERE date(first_seen_at) = date('now', 'localtime')")
    tracks = scalar("SELECT COUNT(*) FROM job_track WHERE is_active = 1")
    scores = scalar("SELECT COUNT(*) FROM job_score")
    running = scalar("SELECT COUNT(*) FROM task WHERE status IN ('pending','running')")

    latest = query_one(
        "SELECT platform, status, message, updated_at FROM task ORDER BY id DESC LIMIT 1"
    )

    known = set(registered_platforms())
    platforms = []
    for p in PLATFORMS:
        scan = query_one(
            "SELECT MAX(updated_at) AS last_at FROM task"
            " WHERE platform = ? AND status = 'success' AND type IN ('scan','detail','company')",
            (p["key"],),
        )
        login = query_one(
            "SELECT status, updated_at FROM task WHERE platform = ? AND type = 'login'"
            " ORDER BY id DESC LIMIT 1",
            (p["key"],),
        )
        # 声明「已登录」的依据只有一条：最近一次登录动作是成功的。
        # 这不能保证 cookie 没被平台踢掉——真实能不能抓，跑一次采集才算数。
        logged_in = bool(login and login["status"] == "success")
        last_scan = scan["last_at"] if scan else None
        platforms.append(
            {
                **p,
                "registered": p["key"] in known,
                "logged_in": logged_in,
                "collected": bool(last_scan),
                # connected 保留给老前端语义：登录过或采过，就算接上了
                "connected": logged_in or bool(last_scan),
                "status": "idle",
                "last_sync_at": last_scan,
                "last_login_at": login["updated_at"] if login else None,
                "last_login_ok": bool(login and login["status"] == "success") if login else None,
            }
        )

    return ok(
        {
            "jobs_total": jobs_total,
            "jobs_active": jobs_active,
            "jobs_today": jobs_today,
            "tracks": tracks,
            "scores": scores,
            "tasks_running": running,
            "last_task": latest,
            "platforms": platforms,
        }
    )