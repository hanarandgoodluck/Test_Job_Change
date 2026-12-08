"""M5 简历中心自测：本地拆解 + 技能缺口对照（不接模型）。

跑法：
    cd F:\\test\\Test_Job_Change
    .\\.venv\\Scripts\\python.exe scripts\\m5_resume_selftest.py

临时库，不碰你真实的 data/zeqi.db。
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP = Path(tempfile.mkdtemp(prefix="zeqi_resume_"))
os.environ["ZEQI_DATA_DIR"] = str(TMP)
os.environ["ZEQI_NO_SCHEDULER"] = "1"

from app import create_app                     # noqa: E402
from app.db import migrate                      # noqa: E402
from app.db.conn import connect                 # noqa: E402
from app.engine import resume as R              # noqa: E402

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


SAMPLE = """张伟
男 | 33岁 | 重庆 | 13812345678 | zhangwei@example.com

求职意向
测试开发工程师 / 测试经理

专业技能
Python、pytest、Selenium、JMeter、Postman、MySQL、Redis、Docker、K8s、Linux、Git

工作经历
2021.03 - 至今  某汽车科技公司  测试经理
负责项目管理工作，带 5 人小组，从 0 搭建自动化测试平台

项目经历
AI 测试平台：Python + Flask + Vue + MySQL

教育背景
2013 - 2017  重庆大学  软件工程  本科
"""


def seed_jobs() -> None:
    conn = connect()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rows = [
        ("boss", "j1", "高级测试开发", "A 公司", "重庆", "pytest 自动化测试，熟悉 Python，Kafka",
         "岗位职责：负责测试平台开发与维护，要求具备自动化测试经验，熟悉 Python，了解 Kafka 消息队列，"
         "能够独立完成测试工具的设计与落地。", 1),
        ("boss", "j2", "测试专家", "B 公司", "重庆", "自动化测试",
         "负责质量体系建设与接口测试方案设计，熟悉 Docker 容器化与 CI 流水线，"
         "有大型项目测试架构经验优先，需要推动研发流程改进。", 1),
        ("boss", "j3", "行政专员", "C 公司", "重庆", "",
         "负责日常行政事务与前台接待、办公用品采购、会议室管理与来访登记等综合性支持工作。", 1),
        ("liepin", "j4", "Java 开发", "D 公司", "成都", "java",
         "熟悉 Java 与 Spring 生态，参与微服务架构设计与开发，要求掌握 MySQL 调优，"
         "有高并发系统经验加分，负责核心交易链路的稳定性建设。", 1),
        ("zhaopin", "j5", "已下线岗位", "E 公司", "重庆", "python",
         "该岗位已经下线，不应进入对照样本：负责 Python 自动化测试框架搭建与用例维护工作。", 0),
    ]
    for platform, pid, title, company, city, skills, jd, active in rows:
        conn.execute(
            "INSERT INTO job (platform, platform_job_id, url, title, company, company_key, city, skills,"
            " jd_text, is_active, first_seen_at, last_seen_at, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (platform, pid, "", title, company, company, city, skills, jd, active, now, now, now, now),
        )
    conn.commit()
    conn.close()


def main() -> int:
    migrate.upgrade()
    seed_jobs()
    app = create_app()
    client = app.test_client()

    # ---------------- 1. 拆解 ----------------
    section("1. 拆解")
    parsed = R.parse(SAMPLE)
    keys = [s["key"] for s in parsed["sections"]]
    check("认出 5 个板块", [k for k in keys if k != "other"] == ["intent", "skills", "work", "project", "edu"], str(keys))
    check("未归类里是姓名那一行", parsed["sections"][0]["key"] == "other", str(parsed["sections"][0])[:80])
    check("字数按去空白算", parsed["stats"]["chars"] == len("".join(SAMPLE.split())), str(parsed["stats"]["chars"]))
    check("识别手机号", parsed["stats"]["has_phone"] is True)
    check("识别邮箱", parsed["stats"]["has_email"] is True)
    check("认出 9 年经验之类的年限", parsed["stats"]["years"] == 0, str(parsed["stats"]["years"]))
    check("技能抽到了 Python", "Python" in parsed["skills"], str(parsed["skills"]))
    check("技能抽到了 K8s→Kubernetes", "Kubernetes" in parsed["skills"], str(parsed["skills"]))
    check("没写的板块会列出来", "证书奖项" not in parsed["missing_sections"], str(parsed["missing_sections"]))

    body_line = R.parse("工作经历\n负责项目管理工作，带 5 人小组，日常排期")
    check(
        "正文里的「负责项目管理工作」不被当成小标题",
        [s["key"] for s in body_line["sections"]] == ["work"],
        str([s["key"] for s in body_line["sections"]]),
    )

    numbered = R.parse("一、专业技能\nPython、MySQL\n二、工作经历\n2020 - 2023 某公司 测试")
    check(
        "带「一、」「二、」序号的小标题也认",
        [s["key"] for s in numbered["sections"]] == ["skills", "work"],
        str([s["key"] for s in numbered["sections"]]),
    )

    merged = R.parse("工作经历\n2020 - 2022 A 公司\n工作经历\n2022 - 2024 B 公司")
    check("同一个小标题出现两次会合并", len(merged["sections"]) == 1, str(len(merged["sections"])))

    years = R.parse("专业技能\nPython\n工作经历\n9 年测试经验，做过测试经理")
    check("抽出年限 9 年", years["stats"]["years"] == 9, str(years["stats"]["years"]))

    check("空文本不炸", R.parse("")["sections"] == [] and R.parse("")["skills"] == [])

    # ---------------- 2. 缺口对照 ----------------
    section("2. 缺口对照")
    jobs = [
        {"id": 1, "title": "高级测试开发", "company": "A", "city": "重庆", "jd_text": "pytest 自动化测试 Python", "skills": ""},
        {"id": 2, "title": "测试专家", "company": "B", "city": "重庆", "jd_text": "接口测试 Docker", "skills": ""},
        {"id": 3, "title": "行政", "company": "C", "city": "重庆", "jd_text": "行政事务", "skills": ""},
    ]
    gap = R.gap(["Python", "自动化测试"], jobs)
    check("没提到技能词的 JD 不进分母", gap["sample_jobs"] == 2 and gap["skipped_jobs"] == 1,
          f"{gap['sample_jobs']}/{gap['skipped_jobs']}")
    check("需求技能数正确", gap["demanded_skills"] == 5, str(gap["demanded_skills"]))
    check("缺口 = Docker + 接口测试 + 测试开发", [r["name"] for r in gap["missing"]] == ["Docker", "接口测试", "测试开发"],
          str([r["name"] for r in gap["missing"]]))
    check("覆盖率 2/5（标题里的「测试开发」也算要求）", abs(gap["coverage"] - 0.4) < 0.01, str(gap["coverage"]))
    check("样例岗位带公司", gap["missing"][0]["samples"][0]["company"] == "B", str(gap["missing"][0]["samples"]))

    weighted = R.gap(["Python"], [
        {"id": 1, "title": "a", "jd_text": "Python", "skills": ""},
        {"id": 2, "title": "b", "jd_text": "Python", "skills": ""},
        {"id": 3, "title": "c", "jd_text": "Java", "skills": ""},
    ])
    check("加权覆盖率 2/3 而不是按词 1/2", abs(weighted["coverage"] - 0.667) < 0.01, str(weighted["coverage"]))
    check("按词覆盖率是 1/2", abs(weighted["coverage_words"] - 0.5) < 0.01, str(weighted["coverage_words"]))

    empty = R.gap([], [])
    check("没有 JD 时覆盖率为 0 且不报错", empty["coverage"] == 0 and empty["sample_jobs"] == 0)
    check("多条 JD 只留 3 个样例",
          len(R.gap(["Python"], [{"id": i, "title": f"t{i}", "jd_text": "Java", "skills": ""} for i in range(6)])
              ["missing"][0]["samples"]) == 3)

    extra = R.gap(["Python", "Tableau"], [{"id": 1, "title": "a", "jd_text": "Python", "skills": ""}])
    check("你写了但没人要的进 extra", extra["extra"] == ["Tableau"], str(extra["extra"]))

    # ---------------- 3. 接口 ----------------
    section("3. 接口")
    created = client.post("/api/resumes", json={"name": "母版", "raw_text": SAMPLE, "is_master": True}).get_json()
    check("新建简历", created["code"] == 0, str(created)[:120])
    resume_id = created["data"]["id"]
    check("新简历自带解析结果", len(created["data"]["resume"]["sections"]) >= 5)
    check("新简历标了母版", created["data"]["resume"]["is_master"] is True)

    check("空名字被拒", client.post("/api/resumes", json={"name": " ", "raw_text": SAMPLE}).get_json()["code"] != 0)
    check("正文太短被拒", client.post("/api/resumes", json={"name": "x", "raw_text": "短"}).get_json()["code"] != 0)

    second = client.post("/api/resumes", json={"name": "测试开发方向", "raw_text": SAMPLE}).get_json()["data"]["id"]
    listed = client.get("/api/resumes").get_json()["data"]
    check("列表按母版优先排", listed["items"][0]["id"] == resume_id, str([i["id"] for i in listed["items"]]))
    check("列表带技能与统计", "Python" in listed["items"][0]["skills"] and listed["items"][0]["stats"]["chars"] > 0)

    detail = client.get(f"/api/resumes/{resume_id}").get_json()["data"]
    check("详情带原文与板块", detail["raw_text"].startswith("张伟") and detail["sections"])

    updated = client.put(f"/api/resumes/{resume_id}", json={"raw_text": SAMPLE + "\n证书\nPMP"}).get_json()
    check("改正文后重新解析", "项目管理" in updated["data"]["resume"]["skills"], str(updated["data"]["resume"]["skills"]))
    check("改成空名字被拒", client.put(f"/api/resumes/{resume_id}", json={"name": ""}).get_json()["code"] != 0)
    check("改不存在的简历报错", client.put("/api/resumes/9999", json={"name": "x"}).get_json()["code"] != 0)

    client.put(f"/api/resumes/{second}", json={"is_master": True})
    masters = [i for i in client.get("/api/resumes").get_json()["data"]["items"] if i["is_master"]]
    check("母版同时只能有一个", len(masters) == 1 and masters[0]["id"] == second, str([m["id"] for m in masters]))

    gap_api = client.get(f"/api/resumes/{resume_id}/gap?city=重庆&keyword=测试").get_json()
    check("缺口接口可用", gap_api["code"] == 0, str(gap_api)[:120])
    check("只统计在招且有 JD 的岗位", gap_api["data"]["sample_jobs"] == 2,
          str(gap_api["data"]["sample_jobs"]))
    check("缺口接口带 caveat", "词库" in gap_api["data"]["caveat"])
    check("缺口接口回显过滤条件", gap_api["data"]["filter"]["city"] == "重庆")

    other_city = client.get(f"/api/resumes/{resume_id}/gap?city=成都").get_json()["data"]
    check("换城市换样本", other_city["sample_jobs"] == 1, str(other_city["sample_jobs"]))
    check("成都那条要求 Java", any(r["name"] == "Java" for r in other_city["missing"]) or "Java" in other_city["resume_skills"],
          str([r["name"] for r in other_city["missing"]]))

    check("不存在的简历查缺口报错", client.get("/api/resumes/9999/gap").get_json()["code"] != 0)
    check("limit 非法被拒", client.get(f"/api/resumes/{resume_id}/gap?limit=abc").get_json()["code"] != 0)

    check("删简历", client.delete(f"/api/resumes/{resume_id}").get_json()["code"] == 0)
    check("删两次第二次报错", client.delete(f"/api/resumes/{resume_id}").get_json()["code"] != 0)

    print(f"\n结果：{PASS} 通过，{FAIL} 失败")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    try:
        code = main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(code)