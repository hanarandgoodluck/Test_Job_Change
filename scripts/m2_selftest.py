r"""M2 自测：去重归组、十维打分、分档、行情分位、技能词频。

不碰浏览器，只读本地库：

    .\.venv\Scripts\python.exe scripts\m2_selftest.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db.migrate import current_versions, upgrade  # noqa: E402
from app.engine import dedup, market, score  # noqa: E402
from app.engine.dims import AXIS_A, AXIS_B, DEFAULT_WEIGHTS  # noqa: E402
from app.engine.skills import extract_skills  # noqa: E402


def check(label, condition, detail=""):
    print(f"  [{'PASS' if condition else 'FAIL'}] {label}{('  ' + str(detail)) if detail else ''}")
    if not condition:
        raise SystemExit(f"自测失败：{label}")


def main() -> None:
    print("== 1. 迁移 ==")
    print(f"  新应用：{upgrade() or '无（已最新）'}")
    print(f"  版本：{current_versions()}")

    print("== 2. 标题相似度 ==")
    same = dedup.title_similarity("Java/Go/C#/C转Python开发工程师", "Java/Go/C#/C 转 Python 开发工程师")
    other = dedup.title_similarity("高级后端工程师", "数据分析工程师")
    check("同一岗位不同排版 ≈1.0", same >= 0.9, round(same, 3))
    check("不同岗位 <0.5", other < 0.5, round(other, 3))

    print("== 3. 技能抽取 ==")
    s = extract_skills("Python 后端开发（Flask + MySQL + Redis）", '["Python","Flask"]')
    print(f"    {s}")
    check("抽到 Python/Flask/MySQL/Redis", {"Python", "Flask", "MySQL", "Redis"} <= set(s))
    check("Go 不误命中 google", "Go" not in extract_skills("google 广告优化师"))
    check("空输入安全", extract_skills(None, "") == [])

    print("== 4. 分档与覆盖率规则 ==")
    check("S 线", score.grade_of(85, 0.9, []) == "S")
    check("证据不足封顶 A", score.grade_of(85, 0.4, []) == "A")
    check("红线直接 D", score.grade_of(85, 0.9, ["外包/人力/驻场"]) == "D")
    check("72 分给 A", score.grade_of(72, 0.9, []) == "A")
    check("71.9 给 B", score.grade_of(71.9, 0.9, []) == "B")

    print("== 5. 轴内重归一化（未知维度不拉低分数）==")
    track = {"weights": "{}", "axis_ratio": 0.5, "city": "重庆", "keyword": "python", "salary_floor": 12000}
    job_known = {
        "title": "Python 后端开发工程师",
        "company": "重庆某科技有限公司",
        "salary_min": 15000,
        "salary_max": 25000,
        "salary_months": 12,
        "city": "重庆",
        "district": "渝北区",
        "exp_req": "3-5年",
        "first_seen_at": "2026-12-08 00:00:00",
        "skills": '["Flask","MySQL"]',
        "source_keyword": "python",
    }
    ctx = {"track": track, "skills": ["Flask", "MySQL"], "market_p50": None, "days_old": 1}
    from app.engine.dims import evaluate

    dims = evaluate(job_known, ctx)
    unknown = [k for k, v in dims.items() if not v["known"]]
    check("WLB 与团队资源恒为未知（M2 无 JD）", {"wlb", "resource"} <= set(unknown), unknown)
    check("十维齐全", len(dims) == 10)
    check("A 轴 5 维 / B 轴 5 维", len(AXIS_A) == 5 and len(AXIS_B) == 5)

    result = score.score_job(job_known, track, None, 1)
    print(f"    总分 {result['total']} 档 {result['grade']} 覆盖率 {result['evidence_rate']}")
    print(f"    A 轴 {result['axis_a']} / B 轴 {result['axis_b']}")
    check("有分数且在 0~100", 0 < result["total"] <= 100)
    check("覆盖率介于 0~1", 0 < result["evidence_rate"] <= 1)

    print("== 6. 红线：外包公司判 D ==")
    out_job = {**job_known, "company": "某某人力资源服务有限公司", "title": "Python 开发（驻场）"}
    out = score.score_job(out_job, track, None, 1)
    check("命中外包红线", out["redlines"] != [], out["redlines"])
    check("红线岗位判 D", out["grade"] == "D", out["grade"])

    print("== 7. 真实数据：归组 + 打分 ==")
    track_row = score.ensure_default_track()
    print(f"    当前方向：#{track_row['id']} {track_row['name']}（{track_row['city']} / {track_row['keyword']}）")
    group = dedup.rebuild_groups()
    print(f"    归组：扫描 {group['scanned']} 条，{group['groups']} 组，折叠 {group['merged']} 条")
    result = score.recalc_all()
    print(f"    打分：{result['scored']} 条，均分 {result['avg_total']}，平均覆盖率 {result['avg_evidence']}")
    print(f"    分档分布：{result['grades']}")

    print("== 8. 行情 ==")
    stats = market.salary_stats("重庆", "python")
    print(f"    重庆/python 样本 {stats['sample']}，够不够 {stats['enough']}，P50 {stats.get('p50')}，区间 {stats['min']}-{stats['max']}")
    if not stats["enough"]:
        check("样本不足时不给分位数", "p50" not in stats)
    summary = market.summary()
    top = [f"{x['skill']}({x['count']})" for x in summary["skills"][:8]]
    print(f"    技能 TOP8：{'、'.join(top) or '无'}")
    check("技能榜可按库内数据出结果", len(summary["skills"]) > 0)

    print("\nM2 后端链路自测通过 ✅")
    print("抽查一条岗位的十维明细：")
    conn_job = None
    from app.db.conn import connect

    conn = connect()
    conn.row_factory = lambda cur, row: dict(zip([c[0] for c in cur.description], row))
    row = conn.execute(
        "SELECT j.title, j.company, s.total, s.grade, s.dims, s.evidence_rate"
        " FROM job j JOIN job_score s ON s.job_id = j.id ORDER BY s.total DESC LIMIT 1"
    ).fetchone()
    conn.close()
    if row:
        dims = json.loads(row["dims"])["dims"]
        print(f"  {row['title']} @ {row['company']} → {row['total']} 分 {row['grade']} 级（覆盖率 {row['evidence_rate']}）")
        for key, dim in dims.items():
            stars = "未知" if dim["stars"] is None else f"{dim['stars']}★"
            print(f"    [{dim['axis']}] {dim['label']:<6} {stars:<6} {dim['evidence']}")


if __name__ == "__main__":
    main()