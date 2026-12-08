"""Offer 折算：把「月薪 × 几薪」换成「一年到底值多少」，再换成「每小时值多少」。

口径先说清楚，因为不同口径算出来的结论常常相反：

1. **年现金** = 月薪 × 发薪月数 + 年终奖 + 股票折算。股票不是现金，所以单独再给一个
   `cash_only`（不含股票），免得把纸面财富当工资花。
2. **首年现金** = 试用期按比例打折、年终奖按在职月份折算。跳槽第一年往往比稳态少一截，
   这一栏是很多人算漏的。
3. **有效时薪** = 年现金 ÷（在场时间 + 通勤时间）。
   在场时间 = 工作日 ×（8 小时 + 日均加班）；通勤时间 = 需要到岗的天数 × 往返通勤。
   这一栏才是「这份工作有多贵」的真正答案：月薪一样，单休 + 每天多 1 小时加班 + 单程 50 分钟，
   时薪能差出四成。

工作日是按 `work_system` 估的年均值（已扣掉 11 天法定假日）：
双休 250 天、大小周 275 天、单休 301 天。这些是估计值，不是精确日历——
它的用途是横向比较，不是拿去和 HR 对账。
"""

from __future__ import annotations

import json
from datetime import datetime

from ..db.conn import connect

WORK_DAYS = {
    "double": {"label": "双休", "days": 250},
    "bigsmall": {"label": "大小周", "days": 275},
    "single": {"label": "单休", "days": 301},
}

BASE_HOURS = 8.0
STATUS_LABEL = {"pending": "在考虑", "accepted": "已接受", "rejected": "已拒"}

FIELDS = (
    "job_id", "company", "title", "city", "base_monthly", "months_per_year",
    "bonus_year", "equity_year", "work_system", "overtime_hours", "commute_min",
    "remote_days", "probation_months", "probation_ratio", "status", "notes",
)


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _num(value, default: float = 0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def compute(offer: dict) -> dict:
    """纯计算，不碰库。给一个 offer 行，返回折算结果。"""
    months = int(_num(offer.get("months_per_year"), 12) or 12)
    months = max(1, min(24, months))
    base = _num(offer.get("base_monthly"))
    bonus = _num(offer.get("bonus_year"))
    equity = _num(offer.get("equity_year"))

    system = (offer.get("work_system") or "double").strip()
    if system not in WORK_DAYS:
        system = "double"
    work_days = WORK_DAYS[system]["days"]

    overtime = max(0.0, _num(offer.get("overtime_hours")))
    commute = max(0, _num(offer.get("commute_min")))
    remote = max(0, min(5, int(_num(offer.get("remote_days")))))
    probation = max(0, min(12, int(_num(offer.get("probation_months")))))
    ratio = _num(offer.get("probation_ratio"), 0.8)
    if ratio <= 0 or ratio > 1:
        ratio = 0.8

    annual_cash = base * months + bonus
    annual_total = annual_cash + equity

    # 首年：前 p 个月按试用期比例发，年终那几个月（13/14 薪）和奖金按在职月份折算。
    # 注意「14 薪」里多出来的 2 个月是年底发的，所以满一年能拿全，不满一年按比例。
    steady_months = 12 - probation
    paid_months_first_year = probation * ratio + steady_months
    extra_months = max(0, months - 12)
    prorate = steady_months / 12
    first_year = (
        base * paid_months_first_year
        + base * extra_months * prorate
        + bonus * prorate
        + equity * prorate
    )

    # 到岗天数：远程天数按周折掉（一年约 52 周，按 250 个工作日摊）
    onsite_days = work_days * (5 - remote) / 5
    onsite_hours = work_days * (BASE_HOURS + overtime)
    commute_hours = onsite_days * (commute * 2 / 60)

    effective_hours = onsite_hours + commute_hours
    hourly = annual_total / effective_hours if effective_hours > 0 else 0
    # 只算在场、不含通勤，用来拆出「通勤吃掉多少」
    hourly_onsite = annual_total / onsite_hours if onsite_hours > 0 else 0

    return {
        "annual_total": round(annual_total),
        "annual_cash": round(annual_cash),
        "first_year": round(first_year),
        "equity_share": round(equity / annual_total, 3) if annual_total else 0,
        "work_days": work_days,
        "work_system_label": WORK_DAYS[system]["label"],
        "weekly_hours": round((BASE_HOURS + overtime) * 5, 1),
        "onsite_hours_year": round(onsite_hours),
        "commute_hours_year": round(commute_hours),
        "commute_share": round(commute_hours / effective_hours, 3) if effective_hours else 0,
        "effective_hourly": round(hourly, 1),
        "hourly_onsite": round(hourly_onsite, 1),
        "monthly_effective": round(hourly * 174, 0),  # 按月 174 小时折算，方便和月薪对照
    }


def warnings(offer: dict, calc: dict) -> list[dict]:
    """这个 offer 自己的风险提醒（跟别人比的那部分在 compare 里）。"""
    out = []
    if calc["equity_share"] >= 0.25:
        out.append({"level": "warn", "text": f"股票/期权占年包 {round(calc['equity_share'] * 100)}%，不是现金，别当工资花"})
    if _num(offer.get("commute_min")) >= 60:
        out.append({"level": "warn", "text": f"单程通勤 {int(_num(offer.get('commute_min')))} 分钟，一年在路上约 {calc['commute_hours_year']} 小时"})
    if (offer.get("work_system") or "double") != "double":
        out.append({"level": "warn", "text": f"{calc['work_system_label']}，一年比双休多上 {calc['work_days'] - 250} 天班"})
    if _num(offer.get("overtime_hours")) >= 2:
        out.append({"level": "warn", "text": f"日均加班 {_num(offer.get('overtime_hours'))} 小时，周工时 {calc['weekly_hours']} 小时"})
    if int(_num(offer.get("probation_months"))) >= 3 and _num(offer.get("probation_ratio"), 0.8) < 0.9:
        out.append(
            {
                "level": "info",
                "text": f"试用期 {int(_num(offer.get('probation_months')))} 个月打 {round(_num(offer.get('probation_ratio'), 0.8) * 100)}%，首年比稳态少约 {round(calc['annual_total'] - calc['first_year'])} 元",
            }
        )
    if calc["effective_hourly"] and calc["hourly_onsite"]:
        gap = 1 - calc["effective_hourly"] / calc["hourly_onsite"]
        if gap >= 0.1:
            out.append({"level": "info", "text": f"通勤吃掉了 {round(gap * 100)}% 的时薪"})
    return out


def compare(offers: list[dict]) -> dict:
    """2~5 个 offer 并排。返回每家的折算 + 相对结论 + 雷达数据。"""
    if not offers:
        return {"items": [], "best": {}, "dimensions": [], "series": [], "notes": []}

    items = []
    for offer in offers:
        calc = compute(offer)
        items.append({**offer, "calc": calc, "warnings": warnings(offer, calc)})

    def best_of(key: str, reverse: bool = False) -> dict | None:
        values = [(i, it["calc"][key]) for i, it in enumerate(items) if it["calc"].get(key)]
        if not values:
            return None
        idx, value = (min(values, key=lambda x: x[1]) if reverse else max(values, key=lambda x: x[1]))
        return {"id": items[idx]["id"], "company": items[idx]["company"], "value": value}

    best = {
        "annual_total": best_of("annual_total"),
        "first_year": best_of("first_year"),
        "effective_hourly": best_of("effective_hourly"),
        "least_overtime": best_of("weekly_hours", reverse=True),
        "shortest_commute": None,
    }
    commute_values = [(i, _num(it.get("commute_min"))) for i, it in enumerate(items)]
    if commute_values:
        idx, value = min(commute_values, key=lambda x: x[1])
        best["shortest_commute"] = {"id": items[idx]["id"], "company": items[idx]["company"], "value": value}

    # 雷达：四个能算出来的维度，0~100 相对归一化（最好的 100，最差的 55，避免图形塌成一点）
    dims = [
        ("年现金", "annual_total", False),
        ("有效时薪", "effective_hourly", False),
        ("可支配时间", "weekly_hours", True),
        ("通勤", "commute_min", True),
    ]
    dimensions = [d[0] for d in dims]
    series = []
    for item in items:
        values = []
        for _, key, reverse in dims:
            raw = _num(item["calc"].get(key) if key != "commute_min" else item.get("commute_min"))
            values.append(raw)
        series.append({"name": item["company"], "raw": values})

    for dim_index in range(len(dims)):
        raw_list = [s["raw"][dim_index] for s in series]
        lo, hi = min(raw_list), max(raw_list)
        reverse = dims[dim_index][2]
        for s in series:
            value = s["raw"][dim_index]
            if hi == lo:
                score = 100
            else:
                ratio = (value - lo) / (hi - lo)
                score = 100 - ratio * 45 if reverse else 55 + ratio * 45
            s.setdefault("scores", []).append(round(score, 1))

    radar = [
        {"name": s["name"], "value": s["scores"], "raw": s["raw"]}
        for s in series
    ]

    # 相对结论：最值得注意的三条
    notes = []
    cash_best = best.get("annual_total")
    hourly_best = best.get("effective_hourly")
    if cash_best and hourly_best and cash_best["id"] != hourly_best["id"]:
        cash_offer = next(i for i in items if i["id"] == cash_best["id"])
        hourly_offer = next(i for i in items if i["id"] == hourly_best["id"])
        notes.append(
            {
                "level": "warn",
                "text": (
                    f"{cash_best['company']} 年包最高（{cash_best['value']:.0f}），"
                    f"但有效时薪最高的是 {hourly_best['company']}（{hourly_best['value']:.0f} 元/时）。"
                    f"差的那 {round(cash_offer['calc']['annual_total'] - hourly_offer['calc']['annual_total'])} 元，"
                    f"是拿时间换的。"
                ),
            }
        )
    cheap = min(items, key=lambda i: i["calc"]["effective_hourly"])
    rich = max(items, key=lambda i: i["calc"]["annual_total"])
    if cheap["id"] != rich["id"]:
        cheap_hours = cheap["calc"]["onsite_hours_year"] + cheap["calc"]["commute_hours_year"]
        rich_hours = rich["calc"]["onsite_hours_year"] + rich["calc"]["commute_hours_year"]
        if rich_hours - cheap_hours >= 200:
            notes.append(
                {
                    "level": "info",
                    "text": f"{rich['company']} 一年比 {cheap['company']} 多投入约 {int(rich_hours - cheap_hours)} 小时。",
                }
            )

    shortest = best.get("shortest_commute")
    if shortest and shortest["value"] >= 45:
        notes.append({"level": "info", "text": f"通勤最短的 {shortest['company']} 单程也要 {int(shortest['value'])} 分钟，建议实际跑一次。"})
    if not notes:
        notes.append({"level": "info", "text": "几个选择在折算后差别不大，这时候该比的就不是钱了：团队、业务方向、能不能学到东西。"})

    return {
        "items": items,
        "best": best,
        "dimensions": dimensions,
        "radar": radar,
        "notes": notes,
        "caveat": "工作日按 250/275/301 天估算（已扣法定假日），加班与通勤按你填的均值；这是横向比较用的，不是跟 HR 对账用的。",
    }


# ---------------- 读写 ----------------


def list_offers() -> list[dict]:
    conn = connect()
    try:
        rows = conn.execute("SELECT * FROM offer ORDER BY id DESC").fetchall()
    finally:
        conn.close()
    out = []
    for row in rows:
        item = dict(row)
        item["calc"] = compute(item)
        item["warnings"] = warnings(item, item["calc"])
        item["status_label"] = STATUS_LABEL.get(item.get("status") or "pending", "在考虑")
        out.append(item)
    return out


def get_offer(offer_id: int) -> dict | None:
    conn = connect()
    try:
        row = conn.execute("SELECT * FROM offer WHERE id = ?", (offer_id,)).fetchone()
    finally:
        conn.close()
    return dict(row) if row else None


def create_offer(data: dict) -> int:
    ts = _now()
    values = _clean(data)
    conn = connect()
    try:
        cur = conn.execute(
            f"INSERT INTO offer ({', '.join(FIELDS)}, created_at, updated_at)"
            f" VALUES ({', '.join('?' for _ in FIELDS)}, ?, ?)",
            [*(values.get(f) for f in FIELDS), ts, ts],
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def update_offer(offer_id: int, data: dict) -> bool:
    values = _clean(data, partial=True)
    if not values:
        return False
    sets = ", ".join(f"{k} = ?" for k in values)
    conn = connect()
    try:
        cur = conn.execute(
            f"UPDATE offer SET {sets}, updated_at = ? WHERE id = ?",
            [*values.values(), _now(), offer_id],
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def delete_offer(offer_id: int) -> bool:
    conn = connect()
    try:
        cur = conn.execute("DELETE FROM offer WHERE id = ?", (offer_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


INT_FIELDS = {"job_id", "base_monthly", "months_per_year", "bonus_year", "equity_year",
              "commute_min", "remote_days", "probation_months"}
FLOAT_FIELDS = {"overtime_hours", "probation_ratio"}


def _clean(data: dict, partial: bool = False) -> dict:
    out: dict = {}
    for field in FIELDS:
        if field in data:
            value = data[field]
            if value is None or value == "":
                out[field] = None if field == "job_id" else ("" if field in ("title", "city", "notes") else 0)
                continue
            if field in INT_FIELDS:
                out[field] = int(_num(value))
            elif field in FLOAT_FIELDS:
                out[field] = _num(value)
            else:
                out[field] = str(value).strip()
    if not partial:
        out.setdefault("company", "")
        out.setdefault("base_monthly", 0)
        out.setdefault("months_per_year", 12)
        out.setdefault("bonus_year", 0)
        out.setdefault("equity_year", 0)
        out.setdefault("work_system", "double")
        out.setdefault("overtime_hours", 0)
        out.setdefault("commute_min", 0)
        out.setdefault("remote_days", 0)
        out.setdefault("probation_months", 0)
        out.setdefault("probation_ratio", 0.8)
        out.setdefault("status", "pending")
    return out