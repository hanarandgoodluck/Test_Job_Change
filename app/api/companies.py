"""公司清单 / 公司档案 / 公司对比。

公司页是「岗位」之外的第二入口：先看这家公司靠不靠得住，再看它在招什么。
对比只做并排陈列，不做加权合成——权重是主观的，摆出来让人自己判断。
"""

from flask import Blueprint, request

from ..common.response import fail, ok
from ..engine import store

bp = Blueprint("companies", __name__)

SORTS = {"score", "salary", "jobs", "name"}


@bp.get("/companies")
def list_companies():
    try:
        page = max(1, int(request.args.get("page") or 1))
        size = int(request.args.get("size") or 20)
    except ValueError:
        return fail("分页参数必须是整数")

    size = max(1, min(200, size))
    sort = (request.args.get("sort") or "score").strip()
    if sort not in SORTS:
        sort = "score"
    keyword = (request.args.get("q") or "").strip() or None
    industry = (request.args.get("industry") or "").strip() or None
    only_enriched = (request.args.get("enriched") or "").lower() in ("1", "true", "yes")

    total, items, summary = store.list_companies(
        keyword=keyword,
        industry=industry,
        sort=sort,
        page=page,
        size=size,
        only_enriched=only_enriched,
    )
    return ok(
        {
            "total": total,
            "page": page,
            "size": size,
            "sort": sort,
            "summary": summary,
            "items": items,
        }
    )


@bp.get("/companies/compare")
def compare_companies():
    raw = request.args.get("keys") or ""
    keys: list[str] = []
    for item in raw.split(","):
        item = item.strip()
        if item and item not in keys:
            keys.append(item)

    if not 2 <= len(keys) <= 4:
        return fail("公司对比需要选择 2~4 家")

    companies, missing, shared = store.compare_companies(keys)
    if missing:
        return fail(f"找不到这些公司：{'、'.join(missing)}", code=404, http_status=404)

    return ok({"keys": keys, "companies": companies, "shared_skills": shared})


@bp.get("/companies/<path:company_key>")
def get_company(company_key: str):
    data = store.get_company_page(company_key)
    if not data:
        return fail("公司不存在", code=404, http_status=404)
    return ok(data)