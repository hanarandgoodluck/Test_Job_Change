"""行情接口：薪资分位 + 技能词频。"""

from flask import Blueprint, request

from ..common.response import ok
from ..engine import market

bp = Blueprint("market", __name__)


@bp.get("/market/summary")
def summary():
    return ok(market.summary())


@bp.get("/market/salary")
def salary():
    city = (request.args.get("city") or "").strip() or None
    keyword = (request.args.get("keyword") or "").strip() or None
    return ok(market.salary_stats(city, keyword))


@bp.get("/market/skills")
def skills():
    city = (request.args.get("city") or "").strip() or None
    try:
        limit = int(request.args.get("limit") or 20)
    except ValueError:
        limit = 20
    return ok({"items": market.skill_ranking(city, max(1, min(60, limit)))})