r"""M2.5 自测：详情页字段如何改变十维、方向不符如何封顶。

不碰浏览器，纯本地：

    .\.venv\Scripts\python.exe scripts\m25_selftest.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db.migrate import current_versions, upgrade  # noqa: E402
from app.engine import score  # noqa: E402
from app.engine.dims import evaluate, offtrack_reason  # noqa: E402
from app.engine.skills import extract_skills  # noqa: E402

TRACK = {
    "id": 1,
    "weights": "{}",
    "axis_ratio": 0.5,
    "city": "重庆",
    "keyword": "python",
    "salary_floor": None,
}

FULL_JOB = {
    "id": 1,
    "title": "Python 后端开发工程师",
    "company": "重庆某某科技",
    "salary_min": 15000,
    "salary_max": 25000,
    "salary_months": 13,
    "city": "重庆",
    "district": "渝北区",
    "address": "重庆渝北区光电园 3 栋",
    "exp_req": "3-5年",
    "edu_req": "本科",
    "first_seen_at": "2026-12-08 00:00:00",
    "skills": json.dumps(["Python", "Flask", "MySQL"], ensure_ascii=False),
    "jd_text": (
        "岗位职责：负责公司核心业务的后端研发，主导服务拆分与技术方案评审。"
        "任职要求：熟悉 Python，3 年以上经验。福利：周末双休、弹性工作、五险一金。"
    ),
    "welfare": json.dumps(["五险一金", "周末双休", "带薪年假"], ensure_ascii=False),
    "company_size": "500-999人",
    "company_stage": "B轮",
    "company_industry": "人工智能",
    "company_intro": "公司成立于2015年，专注计算机视觉。",
    "detail_fetched_at": "2026-12-08 12:00:00",
}


def check(label, condition, detail=""):
    print(f"  [{'PASS' if condition else 'FAIL'}] {label}{('  ' + str(detail)) if detail else ''}")
    if not condition:
        raise SystemExit(f"自测失败：{label}")


def dims_of(job):
    skills = extract_skills(job.get("title"), job.get("skills"), job.get("jd_text"))
    ctx = {"track": TRACK, "skills": skills, "market_p50": 12500, "days_old": 0}
    return evaluate(job, ctx)


def main() -> None:
    print("== 1. 迁移 ==")
    print(f"  新应用：{upgrade() or '无（已最新）'}")
    versions = current_versions()
    print(f"  版本：{versions}")
    check("004_job_detail 已应用", "004_job_detail" in versions)

    print("== 2. 详情齐全时，十维应该全部有据 ==")
    dims = dims_of(FULL_JOB)
    unknown = [v["label"] for v in dims.values() if not v["known"]]
    known = 10 - len(unknown)
    print(f"    已知 {known}/10，未知：{unknown or '无'}")
    check("WLB 有据（JD 写了双休/弹性）", dims["wlb"]["known"], dims["wlb"]["evidence"])
    check("团队资源有据（公司规模）", dims["resource"]["known"], dims["resource"]["evidence"])
    check("公司稳定性有据（B 轮 + 成立年份）", dims["stability"]["known"], dims["stability"]["evidence"])
    check("行业前景有据（人工智能）", dims["industry"]["known"], dims["industry"]["evidence"])
    check("行业命中景气词给高分", dims["industry"]["stars"] >= 4.0, dims["industry"]["stars"])

    print("== 3. 没抓详情时，不许瞎猜 ==")
    bare = dict(FULL_JOB)
    for key in ("jd_text", "welfare", "company_size", "company_stage", "company_industry", "company_intro"):
        bare[key] = None
    bare["detail_fetched_at"] = None
    bare_dims = dims_of(bare)
    check("WLB 未知", bare_dims["wlb"]["stars"] is None, bare_dims["wlb"]["evidence"])
    check("团队资源未知", bare_dims["resource"]["stars"] is None)
    check("公司稳定性未知", bare_dims["stability"]["stars"] is None)

    print("== 4. 工作强度看 JD 用词 ==")
    bad = dict(FULL_JOB, jd_text="本岗位大小周，单休，经常加班，能接受高强度节奏。", welfare="[]")
    good = dict(FULL_JOB, jd_text="岗位职责：负责后端开发。周末双休，弹性上下班，不加班。", welfare="[]")
    bad_stars = dims_of(bad)["wlb"]["stars"]
    good_stars = dims_of(good)["wlb"]["stars"]
    print(f"    大小周 {bad_stars} / 双休 {good_stars}")
    check("大小周评分低于双休", bad_stars < good_stars)
    check("大小周低于 2.5 星", bad_stars <= 2.5, bad_stars)

    print("== 5. 方向不符（搜 python 搜出售前客服）==")
    sales = dict(FULL_JOB, title="【管理岗】python业务——销售组长", skills=json.dumps(["Python"]))
    check("销售岗被判方向不符", bool(offtrack_reason(sales, TRACK)), offtrack_reason(sales, TRACK))
    check("研发岗不被误判", offtrack_reason(FULL_JOB, TRACK) == "")

    sales_score = score.score_job(sales, TRACK, 12500, 0)
    print(f"    销售岗：{sales_score['total']} / {sales_score['grade']} / {sales_score['flags']}")
    check("跑题岗位封顶 C（≤59）", sales_score["total"] <= 59.0 and sales_score["grade"] in ("C", "D"))
    check("flags 里有原因", bool(sales_score["flags"]))

    print("== 6. 覆盖率收缩：证据少时分数靠向 50 ==")
    thin = dict(bare, salary_min=30000, salary_max=30000, salary_months=12)
    thin_score = score.score_job(thin, TRACK, 12500, 0)
    full_score = score.score_job(FULL_JOB, TRACK, 12500, 0)
    print(f"    证据少的 {thin_score['total']}（覆盖 {thin_score['evidence_rate']}）/ 证据全的 {full_score['total']}（覆盖 {full_score['evidence_rate']}）")
    check("高薪但证据少，拿不到高分", thin_score["total"] < 75, thin_score["total"])
    check("证据覆盖率确实上去了", full_score["evidence_rate"] > thin_score["evidence_rate"])

    print("\n全部通过。")


if __name__ == "__main__":
    main()