"""蹲岗接口。

跟前端打交道只有三件事：管任务、看记录、配通知渠道。
这里同样不碰浏览器——任务到点了由 scheduler 投递给 BrowserWorker。
"""

from flask import Blueprint, request

from ..collectors.registry import platforms
from ..common.response import fail, ok
from ..engine import monitor, notify, scheduler
from ..engine.monitor import QUOTA_TIERS

bp = Blueprint("monitor", __name__)

GRADES = ("S", "A", "B", "C", "D")


def _int(value, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


# ---------------- 总览 ----------------


@bp.get("/overview")
def monitor_overview():
    data = monitor.overview()
    data["scheduler"] = scheduler.status()
    return ok(data)


@bp.get("/meta")
def monitor_meta():
    """新建任务表单要用的选项，一次给全，省得前端写死。"""
    return ok(
        {
            "platforms": platforms(),
            "tiers": QUOTA_TIERS,
            "grades": list(GRADES),
            "kinds": notify.KINDS,
            "fail_limit": monitor.FAIL_LIMIT,
        }
    )


# ---------------- 任务 ----------------


@bp.get("/tasks")
def list_tasks():
    return ok({"items": monitor.list_tasks()})


@bp.post("/tasks")
def create_task():
    body = request.get_json(silent=True) or {}
    platform = (body.get("platform") or "boss").strip()
    keyword = (body.get("keyword") or "").strip()
    city = (body.get("city") or "").strip()

    if platform not in platforms():
        return fail(f"暂不支持的平台：{platform}")
    if not keyword:
        return fail("关键词不能为空")
    if len(keyword) > 40:
        return fail("关键词太长（最多 40 字）")
    if not city:
        return fail("城市不能为空")
    if (body.get("quota_tier") or "standard") not in QUOTA_TIERS:
        return fail("额度档位不存在")
    if (body.get("notify_min_grade") or "B").upper()[:1] not in GRADES:
        return fail("评级门槛只能是 S/A/B/C/D")

    task_id = monitor.create_task(body)
    return ok({"id": task_id, "task": monitor.get_task(task_id)})


@bp.put("/tasks/<int:task_id>")
def update_task(task_id: int):
    if not monitor.get_task(task_id):
        return fail("任务不存在")
    body = request.get_json(silent=True) or {}
    if body.get("platform") and body["platform"] not in platforms():
        return fail(f"暂不支持的平台：{body['platform']}")
    if body.get("quota_tier") and body["quota_tier"] not in QUOTA_TIERS:
        return fail("额度档位不存在")
    monitor.update_task(task_id, body)
    return ok({"task": monitor.get_task(task_id)})


@bp.delete("/tasks/<int:task_id>")
def delete_task(task_id: int):
    if not monitor.delete_task(task_id):
        return fail("任务不存在")
    return ok({"deleted": task_id})


@bp.post("/tasks/<int:task_id>/toggle")
def toggle_task(task_id: int):
    task = monitor.get_task(task_id)
    if not task:
        return fail("任务不存在")
    if task.get("circuit_open_at"):
        return fail("这个任务已熔断，请先点「恢复」")
    enabled = 1 - int(task.get("enabled") or 0)
    monitor.update_task(task_id, {"enabled": bool(enabled)})
    return ok({"task": monitor.get_task(task_id)})


@bp.post("/tasks/<int:task_id>/resume")
def resume_task(task_id: int):
    """人工恢复：清熔断并**立刻可以再跑一轮**（next_run_at 设为现在）。"""
    if not monitor.get_task(task_id):
        return fail("任务不存在")
    monitor.reset_failure(task_id)
    return ok({"task": monitor.get_task(task_id)})


@bp.post("/tasks/<int:task_id>/run")
def run_now(task_id: int):
    """立刻跑一轮（不算额度？算——一样落 monitor_run，也受冷却约束）。"""
    task = monitor.get_task(task_id)
    if not task:
        return fail("任务不存在")
    if task.get("circuit_open_at"):
        return fail("这个任务已熔断，请先点「恢复」")
    if not task.get("enabled"):
        return fail("任务已暂停，先启用")
    quota = monitor.quota_state(task)
    if quota["blocked_reason"]:
        return fail(quota["blocked_reason"])

    from ..collectors.worker import BrowserWorker

    worker = BrowserWorker.instance()
    if worker.busy():
        return fail("有任务正在跑，等它结束再来")

    floor = monitor.max_job_id()
    scan_task_id = worker.submit(
        "scan",
        task["platform"],
        {
            "keyword": task.get("keyword") or "",
            "city": task.get("city") or "全国",
            "limit": int(task.get("scan_limit") or 50),
        },
    )
    run_id = monitor.mark_scheduled(task_id, scan_task_id, monitor.next_run_after(task), job_floor=floor)
    return ok({"run_id": run_id, "scan_task_id": scan_task_id})


# ---------------- 运行记录 ----------------


@bp.get("/runs")
def list_runs():
    limit = _int(request.args.get("limit"), 20)
    task_id = request.args.get("task_id")
    return ok({"items": monitor.list_runs(limit, _int(task_id, 0) or None)})


# ---------------- 冷却 ----------------


@bp.post("/cooldown/clear")
def clear_cooldown():
    monitor.clear_global_cooldown()
    return ok({"cooldown_until": None})


# ---------------- 通知渠道 ----------------


@bp.get("/channels")
def list_channels():
    return ok({"items": notify.list_channels(), "kinds": notify.KINDS})


@bp.post("/channels")
def create_channel():
    body = request.get_json(silent=True) or {}
    try:
        channel_id = notify.save_channel(body)
    except ValueError as exc:
        return fail(str(exc))
    except Exception as exc:  # noqa: BLE001
        return fail(f"配置格式不对：{exc}")
    return ok({"channel": notify.get_channel(channel_id)})


@bp.put("/channels/<int:channel_id>")
def update_channel(channel_id: int):
    if not notify.get_channel(channel_id):
        return fail("渠道不存在")
    body = request.get_json(silent=True) or {}
    try:
        notify.save_channel(body, channel_id)
    except ValueError as exc:
        return fail(str(exc))
    except Exception as exc:  # noqa: BLE001
        return fail(f"配置格式不对：{exc}")
    return ok({"channel": notify.get_channel(channel_id)})


@bp.delete("/channels/<int:channel_id>")
def delete_channel(channel_id: int):
    if not notify.delete_channel(channel_id):
        return fail("渠道不存在")
    return ok({"deleted": channel_id})


@bp.post("/channels/<int:channel_id>/test")
def test_channel(channel_id: int):
    channel = notify.get_channel(channel_id)
    if not channel:
        return fail("渠道不存在")
    title = "Test Job Change · 通知测试"
    body = "这是一条测试消息。收到就说明蹲岗推送通了。\n\n如果你在找工作，祝顺利。"
    ok_flag, message = notify.send(channel.get("kind") or "", channel.get("config") or {}, title, body, [])
    notify.log_notify(channel, title, body, ok_flag, message)
    return ok({"ok": ok_flag, "message": message})


@bp.get("/logs")
def list_logs():
    limit = _int(request.args.get("limit"), 20)
    return ok({"items": notify.list_logs(limit)})