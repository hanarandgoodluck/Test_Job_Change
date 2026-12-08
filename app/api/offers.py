"""Offer 对比接口。"""

from flask import Blueprint, request

from ..common.response import fail, ok
from ..engine import offers

bp = Blueprint("offers", __name__)


@bp.get("/offers")
def list_offers():
    items = offers.list_offers()
    return ok(
        {
            "items": items,
            "total": len(items),
            "systems": offers.WORK_DAYS,
            "statuses": offers.STATUS_LABEL,
        }
    )


@bp.post("/offers")
def create_offer():
    body = request.get_json(silent=True) or {}
    if not (body.get("company") or "").strip():
        return fail("公司名不能为空")
    if int(body.get("base_monthly") or 0) <= 0:
        return fail("月薪要填正数")
    if (body.get("work_system") or "double") not in offers.WORK_DAYS:
        return fail("工作制只有：双休 / 大小周 / 单休")
    offer_id = offers.create_offer(body)
    return ok({"id": offer_id, "offer": offers.get_offer(offer_id)})


@bp.put("/offers/<int:offer_id>")
def update_offer(offer_id: int):
    if not offers.get_offer(offer_id):
        return fail("这个 offer 不存在")
    body = request.get_json(silent=True) or {}
    if body.get("work_system") and body["work_system"] not in offers.WORK_DAYS:
        return fail("工作制只有：双休 / 大小周 / 单休")
    offers.update_offer(offer_id, body)
    return ok({"offer": offers.get_offer(offer_id)})


@bp.delete("/offers/<int:offer_id>")
def delete_offer(offer_id: int):
    if not offers.delete_offer(offer_id):
        return fail("这个 offer 不存在")
    return ok({"deleted": offer_id})


@bp.get("/offers/compare")
def compare_offers():
    raw = (request.args.get("ids") or "").strip()
    ids = [int(x) for x in raw.split(",") if x.strip().isdigit()]
    if len(ids) < 2:
        return fail("至少选 2 个 offer 才能比")
    if len(ids) > 5:
        return fail("最多并排比 5 个，再多眼睛也看不过来")

    picked = []
    for offer_id in ids:
        offer = offers.get_offer(offer_id)
        if offer:
            picked.append(offer)
    if len(picked) < 2:
        return fail("选的 offer 里有不存在的")
    return ok(offers.compare(picked))