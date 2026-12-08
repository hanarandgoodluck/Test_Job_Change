r"""M1 干跑自测：不进浏览器，验证 队列 → 适配器 → 归一化 → 入库 整条链。

用 FakeAdapter 替换 Boss，所以可以放心反复跑，不会碰任何招聘站。

    .\.venv\Scripts\python.exe scripts\m1_selftest.py
"""

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.collectors.base import RawJob, TrackQuery  # noqa: E402
from app.collectors.registry import register  # noqa: E402
from app.collectors.worker import BrowserWorker  # noqa: E402
from app.db.migrate import current_versions, upgrade  # noqa: E402
from app.db.conn import connect  # noqa: E402
from app.engine import store  # noqa: E402
from app.engine.normalize import (  # noqa: E402
    company_key,
    decode_font_digits,
    parse_salary,
    parse_salary_months,
)


class FakeAdapter:
    name = "fake"
    display_name = "干跑平台"

    def ensure_login(self, handle, progress, timeout=300):
        progress(50, "假装扫码中")
        progress(100, "假装登录成功")
        return True

    def search(self, handle, query: TrackQuery, progress):
        assert query.keyword, "关键词没传进来"
        progress(20, "假装翻页 1/3")
        time.sleep(0.2)
        progress(60, "假装翻页 2/3")
        return [
            RawJob(
                platform="fake",
                platform_job_id="A1",
                title="高级后端工程师",
                company="重庆某科技有限公司",
                url="https://example.com/job_detail/A1.html",
                salary_text="18-28K·14薪",
                city="重庆",
                district="渝北区",
                exp_req="3-5年",
                edu_req="本科",
                tags=["3-5年", "本科", "Flask"],
            ),
            RawJob(
                platform="fake",
                platform_job_id="A2",
                title="Python 开发",
                company="成都某某网络有限公司",
                url="https://example.com/job_detail/A2.html",
                salary_text="1.5-2万",
                city="成都",
                district="高新区",
                exp_req="1-3年",
                edu_req="大专",
                tags=["1-3年", "大专"],
            ),
            RawJob(
                platform="fake",
                platform_job_id="A3",
                title="数据工程师",
                company="北京某集团",
                url="https://example.com/job_detail/A3.html",
                salary_text="面议",
                city="北京",
                district="朝阳区",
                exp_req="5-10年",
                edu_req="硕士",
                tags=["5-10年", "硕士"],
            ),
        ]


def check(label, condition, detail=""):
    mark = "PASS" if condition else "FAIL"
    print(f"  [{mark}] {label}{('  ' + detail) if detail else ''}")
    if not condition:
        raise SystemExit(f"自测失败：{label}")


def main() -> None:
    print("== 1. 迁移 ==")
    applied = upgrade()
    print(f"  新应用迁移：{applied or '无（已是最新）'}")
    print(f"  当前版本：{current_versions()}")
    conn = connect()
    cols = {r[1] for r in conn.execute("PRAGMA table_info(job)")}
    conn.close()
    check("job.salary_text 已存在", "salary_text" in cols)

    print("== 2. 薪资解析 ==")
    cases = [
        ("15-25K", (15000, 25000)),
        ("15-25K·14薪", (15000, 25000)),
        ("1.5-2万", (15000, 20000)),
        ("8000-12000", (8000, 12000)),
        ("面议", (None, None)),
        ("", (None, None)),
        ("30-35元/时", (None, None)),          # 时薪不折算，避免污染行情
        ("1000-4500元/月", (1000, 4500)),      # 便宜但确实是月薪，照样保留
    ]
    for text, expect in cases:
        got = parse_salary(text)
        check(f"parse_salary({text!r}) = {got}", got == expect, f"期望 {expect}")
    check("14薪", parse_salary_months("15-25K·14薪") == 14)
    check("默认12薪", parse_salary_months("15-25K") == 12)

    print("== 3. 字体反爬解码（Boss 用 PUA 字符替换数字）==")
    pua = "\ue032\ue031-\ue032\ue036K"           # 浏览器里是 10-15K
    check("PUA 数字还原", decode_font_digits(pua) == "10-15K", decode_font_digits(pua))
    check("带薪数还原", decode_font_digits("\ue032\ue034-\ue032\ue039K·\ue032\ue036薪") == "13-18K·15薪", decode_font_digits("\ue032\ue034-\ue032\ue039K·\ue032\ue036薪"))
    check("幂等（已是明文不变）", decode_font_digits("15-25K") == "15-25K")
    check("空值安全", decode_font_digits("") == "")

    print("== 4. 公司名归一化 ==")
    check(
        company_key("重庆某某科技有限公司") == company_key("重庆某某科技（有限公司）"),
        True,
        company_key("重庆某某科技有限公司"),
    )

    print("== 5. 队列 + 入库（假适配器）==")
    # 上一次跑崩了可能留下假数据，先清干净，保证这个用例可重复
    from app.db.conn import connect as _connect

    _c = _connect()
    _c.execute("DELETE FROM job WHERE platform = 'fake'")
    _c.execute("DELETE FROM job_score WHERE job_id NOT IN (SELECT id FROM job)")
    _c.execute("DELETE FROM task WHERE platform = 'fake'")
    _c.commit()
    _c.close()

    register("fake", FakeAdapter)
    worker = BrowserWorker.instance()

    task_id = worker.submit("scan", "fake", {"keyword": "python", "city": "重庆", "limit": 10})
    print(f"  已提交任务 #{task_id}")

    deadline = time.time() + 20
    task = None
    while time.time() < deadline:
        task = store.get_task(task_id)
        if task and task["status"] in ("success", "failed"):
            break
        time.sleep(0.2)

    check("任务执行完成", task is not None)
    check("任务状态 success", task["status"] == "success", f"实际 {task['status']} / {task['message']}")
    check("进度 100", int(task["progress"]) == 100)
    check("新增 3 条", "新增 3 条" in (task["message"] or ""), task["message"])

    total, items = store.list_jobs(page=1, size=10, platform="fake")
    check("库里有 3 条 fake 岗位", total == 3, f"实际 {total}")

    row = next(i for i in items if i["platform_job_id"] == "A1")
    check("薪资区间入库", (row["salary_min"], row["salary_max"]) == (18000, 28000))
    check("发薪月数入库", row["salary_months"] == 14)
    check("原始薪资文本入库", row["salary_text"] == "18-28K·14薪")

    print("== 6. 重复采集只更新不新增 ==")
    first_seen = row["first_seen_at"]
    task2 = worker.submit("scan", "fake", {"keyword": "python", "city": "重庆", "limit": 10})
    deadline = time.time() + 20
    while time.time() < deadline:
        t2 = store.get_task(task2)
        if t2 and t2["status"] in ("success", "failed"):
            break
        time.sleep(0.2)
    check("第二次任务成功", t2["status"] == "success", t2["message"])
    check("提示全部为更新", "新增 0 条，更新 3 条" in (t2["message"] or ""), t2["message"])

    total2, items2 = store.list_jobs(page=1, size=10, platform="fake")
    check("总数仍为 3（没重复插入）", total2 == 3, f"实际 {total2}")
    row2 = next(i for i in items2 if i["platform_job_id"] == "A1")
    check("first_seen_at 未被覆盖", row2["first_seen_at"] == first_seen, first_seen)

    print("== 7. 登录任务 ==")
    task3 = worker.submit("login", "fake", {})
    deadline = time.time() + 20
    while time.time() < deadline:
        t3 = store.get_task(task3)
        if t3 and t3["status"] in ("success", "failed"):
            break
        time.sleep(0.2)
    check("登录任务成功", t3["status"] == "success", t3["message"])

    print("== 8. 清理干跑数据 ==")
    conn = connect()
    conn.execute("DELETE FROM job WHERE platform = 'fake'")
    conn.execute("DELETE FROM job_score WHERE job_id NOT IN (SELECT id FROM job)")
    conn.execute("DELETE FROM task WHERE platform = 'fake'")
    conn.commit()
    conn.close()
    print("  已清掉 fake 平台的岗位与任务，真实数据未受影响")

    print("\n全部通过 ✅  M1 链路（队列/归一化/入库/去重/进度）可用")


if __name__ == "__main__":
    main()
