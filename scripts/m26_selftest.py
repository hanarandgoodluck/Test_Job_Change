r"""M2.6 自测：公司主页资料如何补「公司稳定性 / 团队资源」。

不碰浏览器，纯本地：

    .\.venv\Scripts\python.exe scripts\m26_selftest.py
"""

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import config  # noqa: E402
from app.config import DB_PATH  # noqa: E402
from app.db.migrate import current_versions, upgrade  # noqa: E402
from app.engine import store  # noqa: E402
from app.engine.dims import evaluate  # noqa: E402
from app.engine.skills import extract_skills  # noqa: E402

TRACK = {
    "id": 1,
    "weights": "{}",
    "axis_ratio": 0.5,
    "city": "重庆",
    "keyword": "python",
    "salary_floor": None,
}

JOB = {
    "id": 1,
    "title": "Python 后端开发工程师",
    "company": "重庆某某科技",
    "company_key": "___selftest___",
    "salary_min": 15000,
    "salary_max": 25000,
    "salary_months": 13,
    "city": "重庆",
    "district": "渝北区",
    "address": "重庆渝北区光电园 3 栋",
    "exp_req": "3-5年",
    "edu_req": "本科",
    "first_seen_at": "2026-12-08 00:00:00",
    "skills": json.dumps(["Python", "Flask"], ensure_ascii=False),
    "jd_text": "负责核心业务后端研发。周末双休。",
    "welfare": json.dumps(["周末双休"], ensure_ascii=False),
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


def cleanup(key="___selftest___"):
    """真库只用来兜底清掉历史遗留的占位行。"""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM company WHERE company_key = ?", (key,))
    conn.commit()
    conn.close()


def main() -> None:
    print("== 1. 迁移 ==")
    print(f"  新应用：{upgrade() or '无（已最新）'}")
    versions = current_versions()
    print(f"  版本：{versions}")
    check("005_company_profile 已应用", "005_company_profile" in versions)

    print("== 2. 只有岗位详情、没补公司：稳定性仍按老规则 ==")
    bare = dict(JOB, company_size=None, company_stage=None, company_intro=None)
    d0 = dims_of(bare)
    check("没融资没规模时稳定性为空", d0["stability"]["stars"] is None, d0["stability"]["evidence"])
    check("团队资源也为空", d0["resource"]["stars"] is None)

    print("== 3. 工商信息能撑起稳定性 ==")
    good_company = {
        "name": "重庆某某科技",
        "size": "100-499人",
        "stage": "B轮",
        "industry": "计算机软件",
        "founded": "2014-03-11",
        "capital": "1250万人民币",
        "biz_status": "存续",
        "job_count": 12,
    }
    good = dict(bare, _company=good_company)
    d1 = dims_of(good)
    print(f"    稳定性 {d1['stability']['stars']} · {d1['stability']['evidence']}")
    check("稳定性有据", d1["stability"]["known"])
    check("成立 10 年以上、注册资本过千万 → 高于 B 轮基准 3.7", d1["stability"]["stars"] > 3.7)
    check("证据里写了工商经营状态", "存续" in d1["stability"]["evidence"])
    check("团队资源用上了公司规模", d1["resource"]["known"])
    check("在招职位数进了资源证据", "在招 12 个职位" in d1["resource"]["evidence"], d1["resource"]["evidence"])

    print("== 4. 注销/吊销的公司直接压到底 ==")
    dead = dict(bare, _company=dict(good_company, biz_status="注销"))
    d2 = dims_of(dead)
    print(f"    注销 → 稳定性 {d2['stability']['stars']} · {d2['stability']['evidence']}")
    check("注销公司稳定性 ≤1.5 星", d2["stability"]["stars"] <= 1.5, d2["stability"]["stars"])

    print("== 5. 存库：upsert / 读取 / 进度 / 失败标记（在临时副本上跑，不碰真库）==")
    tmp = Path(DB_PATH).with_name("_selftest_m26.db")
    if tmp.exists():
        tmp.unlink()
    src = sqlite3.connect(DB_PATH)
    dst = sqlite3.connect(tmp)
    src.backup(dst)
    dst.close()
    src.close()

    origin = config.DB_PATH
    config.DB_PATH = str(tmp)
    try:
        # 副本里抹掉一家，制造「待补」
        conn = sqlite3.connect(tmp)
        key = conn.execute(
            "SELECT company_key FROM job WHERE company_key != '' LIMIT 1"
        ).fetchone()[0]
        conn.execute("DELETE FROM company WHERE company_key = ?", (key,))
        conn.execute("UPDATE job SET company_url = NULL WHERE company_key = ?", (key,))
        conn.commit()
        conn.close()

        base = store.company_progress()
        print(f"    待补示例 {key}：{base}")
        check("抹掉一家后它变成待补", base["pending"] >= 1, base)

        store.upsert_company(key, good_company)
        row = store.get_company(key)
        check("能读回公司档案", bool(row) and row["stage"] == "B轮", key)
        check("enriched_at 已写", bool(row and row["enriched_at"]))
        p1 = store.company_progress()
        print(f"    补之后：{p1}")
        check("待补数少 1", p1["pending"] == base["pending"] - 1, f"{base['pending']} → {p1['pending']}")
        check("已补数多 1", p1["done"] == base["done"] + 1)
        keys = [r["company_key"] for r in store.list_companies_needing_enrich(500)]
        check("补过的公司不在待补列表里", key not in keys)

        store.clear_company_url(key)
        conn = sqlite3.connect(tmp)
        left = conn.execute(
            "SELECT COUNT(*) FROM job WHERE company_key = ? AND company_url IS NOT NULL", (key,)
        ).fetchone()[0]
        conn.close()
        check("clear_company_url 抹掉了错链接", left == 0, left)

        before = store.company_progress()
        # 模拟「这家从没补成功过」：清掉档案再标失败
        conn = sqlite3.connect(tmp)
        conn.execute("DELETE FROM company WHERE company_key = ?", (key,))
        conn.commit()
        conn.close()
        store.mark_company_failed(key, "公司页名对不上（抓到「别人家」）")
        row = store.get_company(key)
        check("失败原因已落库", bool(row and row["failed_reason"]), row["failed_reason"] if row else None)
        after = store.company_progress()
        check("失败的公司计入 failed、不再算待补", after["failed"] == before["failed"] + 1, after)
        keys = [r["company_key"] for r in store.list_companies_needing_enrich(500)]
        check("失败的公司不在待补列表里", key not in keys)
    finally:
        config.DB_PATH = origin
        if tmp.exists():
            tmp.unlink()

    print("\n全部通过。")


if __name__ == "__main__":
    main()