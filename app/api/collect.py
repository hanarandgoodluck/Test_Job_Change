"""采集任务接口。

这里只做「校验参数 + 塞队列 + 回 task_id」，绝不在这里碰浏览器：
真正的浏览器操作全部在 BrowserWorker 线程里（见 collectors/worker.py）。
"""

from flask import Blueprint, request

from ..collectors.registry import platforms
from ..collectors.worker import BrowserWorker
from ..common.response import fail, ok
from ..engine import store

bp = Blueprint("collect", __name__)

MAX_LIMIT = 200


@bp.post("/start")
def start_collect():
    body = request.get_json(silent=True) or {}

    platform = (body.get("platform") or "boss").strip()
    keyword = (body.get("keyword") or "").strip()
    city = (body.get("city") or "全国").strip()

    if platform not in platforms():
        return fail(f"暂不支持的平台：{platform}")
    if not keyword:
        return fail("关键词不能为空")
    if len(keyword) > 40:
        return fail("关键词太长（最多 40 字）")

    try:
        limit = int(body.get("limit") or 50)
    except (TypeError, ValueError):
        return fail("数量必须是整数")
    limit = max(1, min(MAX_LIMIT, limit))

    worker = BrowserWorker.instance()
    task_id = worker.submit(
        "scan",
        platform,
        {"keyword": keyword, "city": city, "limit": limit},
    )
    return ok({"task_id": task_id, "queued": worker.busy()})


@bp.post("/detail")
def start_detail():
    """补全详情页。一次条数由前端限制，条间等待在 worker 里做。"""
    body = request.get_json(silent=True) or {}
    platform = (body.get("platform") or "boss").strip()
    if platform not in platforms():
        return fail(f"暂不支持的平台：{platform}")

    try:
        limit = int(body.get("limit") or 20)
    except (TypeError, ValueError):
        return fail("数量必须是整数")
    # 详情页是风控最紧的地方，单次上限压到 50，别一次点爆
    limit = max(1, min(50, limit))

    worker = BrowserWorker.instance()
    if not store.list_jobs_needing_detail(1, platform=platform):
        return fail(f"{platform} 没有待补详情的岗位")
    if worker.busy():
        return fail("有任务正在跑，等它结束再来")

    task_id = worker.submit("detail", platform, {"limit": limit})
    return ok({"task_id": task_id, "queued": False, "limit": limit})


@bp.post("/company")
def start_company():
    """补全公司主页。公司 id 推不出来，缺链接时要先开一次岗位页，故单次上限更小。"""
    body = request.get_json(silent=True) or {}
    platform = (body.get("platform") or "boss").strip()
    if platform not in platforms():
        return fail(f"暂不支持的平台：{platform}")

    try:
        limit = int(body.get("limit") or 10)
    except (TypeError, ValueError):
        return fail("数量必须是整数")
    limit = max(1, min(30, limit))

    worker = BrowserWorker.instance()
    if not store.list_companies_needing_enrich(1):
        return fail("没有待补的公司")
    if worker.busy():
        return fail("有任务正在跑，等它结束再来")

    task_id = worker.submit("company", platform, {"limit": limit})
    return ok({"task_id": task_id, "queued": False, "limit": limit})


@bp.get("/company/pending")
def company_pending():
    return ok(store.company_progress())


@bp.get("/pending")
def detail_pending():
    platform = (request.args.get("platform") or "").strip() or None
    return ok(store.detail_progress(platform))


@bp.post("/login")
def start_login():
    body = request.get_json(silent=True) or {}
    platform = (body.get("platform") or "boss").strip()
    if platform not in platforms():
        return fail(f"暂不支持的平台：{platform}")

    task_id = BrowserWorker.instance().submit("login", platform, {})
    return ok({"task_id": task_id})


@bp.get("/platforms")
def list_platforms():
    return ok({"platforms": platforms()})


@bp.get("/tasks")
def list_tasks():
    try:
        limit = int(request.args.get("limit") or 10)
    except ValueError:
        limit = 10
    return ok({"items": store.list_tasks(max(1, min(50, limit)))})


@bp.get("/tasks/<int:task_id>")
def get_task(task_id: int):
    task = store.get_task(task_id)
    if not task:
        return fail("任务不存在", code=404, http_status=404)
    return ok(task)