"""岗位列表 / 详情。

服务端分页，前端只传页码和筛选条件。
"""

from flask import Blueprint, request

from ..common.response import fail, ok
from ..engine import store

bp = Blueprint("jobs", __name__)


@bp.get("/jobs")
def list_jobs():
    try:
        page = max(1, int(request.args.get("page") or 1))
        size = int(request.args.get("size") or 20)
    except ValueError:
        return fail("分页参数必须是整数")

    size = max(1, min(100, size))
    platform = (request.args.get("platform") or "").strip() or None
    keyword = (request.args.get("q") or "").strip() or None
    sort = (request.args.get("sort") or "score").strip()

    total, items = store.list_jobs(page=page, size=size, platform=platform, keyword=keyword, sort=sort)
    return ok({"total": total, "page": page, "size": size, "items": items})


@bp.get("/jobs/<int:job_id>")
def get_job(job_id: int):
    job = store.get_job(job_id)
    if not job:
        return fail("岗位不存在", code=404, http_status=404)
    job["company_profile"] = store.get_company(job.get("company_key") or "")
    return ok(job)