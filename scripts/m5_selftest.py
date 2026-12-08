"""M5 自测：每日备份 + Offer 折算（离线，跑在临时库上）。

跑法：
    cd F:\\test\\Test_Job_Change
    .\\.venv\\Scripts\\python.exe scripts\\m5_selftest.py

临时库 + 临时备份目录，测完整个删掉，不碰你自己的 data/zeqi.db。
"""

from __future__ import annotations

import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP = Path(tempfile.mkdtemp(prefix="zeqi_m5_"))
import os  # noqa: E402

os.environ["ZEQI_DATA_DIR"] = str(TMP)
os.environ["ZEQI_NO_SCHEDULER"] = "1"

from app import config, create_app           # noqa: E402
from app.db import migrate                    # noqa: E402
from app.db.conn import connect               # noqa: E402
from app.engine import backup, offers         # noqa: E402

PASS = 0
FAIL = 0


def check(name: str, cond, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [ok] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name} {detail}")


def section(title: str) -> None:
    print(f"\n== {title} ==")


def main() -> int:
    migrate.upgrade()
    app = create_app()
    client = app.test_client()

    # ---------------- 1. 备份 ----------------
    section("1. 备份")
    check("备份目录已建", config.BACKUP_DIR.is_dir())

    first = backup.run_backup(reason="selftest")
    path = config.BACKUP_DIR / first["name"]
    check("备份文件存在", path.is_file(), str(path))
    check("备份有内容", first["size"] > 1000, str(first["size"]))

    # 备份出来的文件必须是个能打开的完整库，而不是半个快照
    conn = sqlite3.connect(str(path))
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        versions = [r[0] for r in conn.execute("SELECT version FROM schema_version")]
    finally:
        conn.close()
    check("备份里有表", {"job", "offer", "monitor_run"} <= tables, str(sorted(tables))[:120])
    check("备份里迁移版本齐全", "009_offer" in versions, str(versions))

    for _ in range(9):
        backup.run_backup(reason="rotation")
    items = backup.list_backups()
    check("只保留 7 份", len(items) == backup.KEEP, f"实际 {len(items)}")
    stamps = [item["created_at"] for item in items]
    check("列表按时间从新到旧", stamps == sorted(stamps, reverse=True), str(stamps))
    check("同一秒内不互相覆盖", len({item["name"] for item in items}) == 7, str([i["name"] for i in items]))

    check("刚备份过不算过期", backup.is_stale() is False)
    conn = connect()
    conn.execute(
        "UPDATE app_setting SET value = ? WHERE key = ?",
        (f"2020-01-01 00:00:00|manual", backup.LAST_KEY),
    )
    conn.commit()
    conn.close()
    check("隔了很久算过期", backup.is_stale() is True)
    result = backup.backup_if_stale()
    check("过期会自动补一份", result is not None and result["name"].endswith(".db"))
    check("补完就不再过期", backup.is_stale() is False)

    # ---------------- 2. Offer 折算 ----------------
    section("2. Offer 折算口径")
    base = {
        "company": "甲公司", "base_monthly": 20000, "months_per_year": 13,
        "bonus_year": 0, "equity_year": 0, "work_system": "double",
        "overtime_hours": 0, "commute_min": 0, "remote_days": 0,
        "probation_months": 0, "probation_ratio": 0.8,
    }
    c = offers.compute(base)
    check("年现金 = 月薪 × 几薪", c["annual_total"] == 260000, str(c["annual_total"]))
    check("双休年工作日 250", c["work_days"] == 250, str(c["work_days"]))
    check("无通勤无加班时薪 = 260000/2000", abs(c["effective_hourly"] - 130) < 0.1, str(c["effective_hourly"]))
    check("无试用期时首年 = 年包", c["first_year"] == c["annual_total"], str(c["first_year"]))

    with_probation = offers.compute({**base, "probation_months": 3})
    expected = 20000 * (3 * 0.8 + 9) + 20000 * 1 * (9 / 12)
    check("试用期 3 个月八折的首年", abs(with_probation["first_year"] - expected) < 1, str(with_probation["first_year"]))

    heavy = offers.compute({**base, "work_system": "single", "overtime_hours": 2, "commute_min": 60})
    check("单休 301 天", heavy["work_days"] == 301, str(heavy["work_days"]))
    check("单休+加班+通勤把时薪打下来", heavy["effective_hourly"] < c["effective_hourly"] * 0.6,
          f"{heavy['effective_hourly']} vs {c['effective_hourly']}")
    check("周工时按 5 天算", heavy["weekly_hours"] == 50.0, str(heavy["weekly_hours"]))

    with_equity = offers.compute({**base, "equity_year": 100000})
    check("股票计入年包", with_equity["annual_total"] == 360000, str(with_equity["annual_total"]))
    check("股票不计入纯现金", with_equity["annual_cash"] == 260000, str(with_equity["annual_cash"]))
    check("股票占比算得出来", abs(with_equity["equity_share"] - 0.278) < 0.01, str(with_equity["equity_share"]))
    check("股票占比高会提醒", any("不是现金" in w["text"] for w in offers.warnings({**base, "equity_year": 100000}, with_equity)))

    remote = offers.compute({**base, "commute_min": 60, "remote_days": 2})
    onsite = offers.compute({**base, "commute_min": 60})
    check("远程天数会减少通勤时间", remote["commute_hours_year"] < onsite["commute_hours_year"],
          f"{remote['commute_hours_year']} vs {onsite['commute_hours_year']}")

    bad = offers.compute({**base, "work_system": "每周七天", "months_per_year": 0})
    check("非法工作制回落到双休", bad["work_system_label"] == "双休", bad["work_system_label"])
    check("几薪为 0 时兜到 12", bad["annual_total"] == 240000, str(bad["annual_total"]))

    # ---------------- 3. 对比 ----------------
    section("3. 并排对比")
    left = {**base, "id": 1, "company": "稳公司"}
    right = {**base, "id": 2, "company": "高薪公司", "base_monthly": 26000, "work_system": "bigsmall",
             "overtime_hours": 1.5, "commute_min": 55}
    result = offers.compare([left, right])
    check("雷达四维", result["dimensions"] == ["年现金", "有效时薪", "可支配时间", "通勤"], str(result["dimensions"]))
    check("雷达每家一组", len(result["radar"]) == 2, str(len(result["radar"])))
    check("雷达分数在 55~100", all(55 <= v <= 100 for s in result["radar"] for v in s["value"]),
          str(result["radar"]))
    check("年现金最高是高价那家", result["best"]["annual_total"]["company"] == "高薪公司")
    check("时薪最高是轻松那家", result["best"]["effective_hourly"]["company"] == "稳公司")
    check("会点出「多拿的钱是时间换的」", any("拿时间换" in n["text"] for n in result["notes"]),
          str(result["notes"]))
    check("只有一个 offer 时不比", offers.compare([left])["items"][0]["company"] == "稳公司")

    # ---------------- 4. 接口 ----------------
    section("4. HTTP 接口")
    created = client.post("/api/offers", json={
        "company": "接口公司", "title": "测试开发", "city": "重庆",
        "base_monthly": 22000, "months_per_year": 14, "work_system": "double",
        "commute_min": 25, "probation_months": 3,
    }).get_json()
    check("建 offer 成功", created["code"] == 0, str(created)[:140])
    offer_id = created["data"]["id"]

    check("空公司名被拒", client.post("/api/offers", json={"base_monthly": 100}).get_json()["code"] != 0)
    check("月薪为 0 被拒",
          client.post("/api/offers", json={"company": "x", "base_monthly": 0}).get_json()["code"] != 0)
    check("非法工作制被拒", client.post("/api/offers", json={
        "company": "x", "base_monthly": 100, "work_system": "997"}).get_json()["code"] != 0)

    listed = client.get("/api/offers").get_json()["data"]
    check("列表带折算结果", listed["items"][0]["calc"]["annual_total"] > 0)
    check("列表带工作制字典", "double" in listed["systems"])

    second = client.post("/api/offers", json={
        "company": "第二家", "base_monthly": 26000, "months_per_year": 13,
        "work_system": "single", "overtime_hours": 2, "commute_min": 70,
    }).get_json()["data"]["id"]

    cmp_data = client.get(f"/api/offers/compare?ids={offer_id},{second}").get_json()
    check("对比接口可用", cmp_data["code"] == 0, str(cmp_data)[:120])
    check("对比返回两家", len(cmp_data["data"]["items"]) == 2)
    check("对比带注意事项", len(cmp_data["data"]["notes"]) >= 1)
    check("一个 offer 不能比", client.get(f"/api/offers/compare?ids={offer_id}").get_json()["code"] != 0)

    updated = client.put(f"/api/offers/{offer_id}", json={"base_monthly": 30000}).get_json()
    check("改月薪", updated["code"] == 0 and updated["data"]["offer"]["base_monthly"] == 30000,
          str(updated)[:120])
    check("改不存在的 offer 报错", client.put("/api/offers/99999", json={"base_monthly": 1}).get_json()["code"] != 0)
    check("删 offer", client.delete(f"/api/offers/{offer_id}").get_json()["code"] == 0)
    check("删两次第二次报错", client.delete(f"/api/offers/{offer_id}").get_json()["code"] != 0)

    backups_api = client.get("/api/system/backups").get_json()
    check("备份接口可用", backups_api["code"] == 0 and backups_api["data"]["items"])
    check("备份接口带恢复说明", "恢复方法" in (backups_api["data"]["hint"] or ""))
    check("手动备份接口可用", client.post("/api/system/backup", json={}).get_json()["code"] == 0)

    print(f"\n结果：{PASS} 通过，{FAIL} 失败")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    try:
        code = main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(code)