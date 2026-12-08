"""行情：薪资分位与技能词频。

最要紧的一条：**样本不足就不出分位数**。
3 条岗位算出来的「中位数」会让人做错决定，宁可只报样本量和区间。
"""

import statistics
from collections import Counter

from ..db.conn import connect
from .skills import extract_skills

MIN_SAMPLE = 20  # 少于这个数只给区间，不给 P25/P50/P75


def _monthly(job: dict) -> float | None:
    low, high = job.get("salary_min"), job.get("salary_max")
    if not low and not high:
        return None
    low = low or high
    high = high or low
    months = job.get("salary_months") or 12
    return (low + high) / 2 * months / 12


def _rows(city: str | None = None, keyword: str | None = None) -> list[dict]:
    sql = "SELECT id, city, source_keyword, salary_min, salary_max, salary_months, skills, title, jd_text FROM job WHERE is_active = 1"
    params: list = []
    if city:
        sql += " AND city = ?"
        params.append(city)
    if keyword:
        # NULL 表示「来源关键词未知」（003 迁移之前抓的岗位），一样算进城市样本，
        # 否则老数据永远凑不够 20 条，分位数永远出不来
        sql += " AND (source_keyword = ? OR source_keyword IS NULL)"
        params.append(keyword)

    conn = connect()
    conn.row_factory = lambda cur, row: dict(zip([c[0] for c in cur.description], row))
    try:
        return [dict(r) for r in conn.execute(sql, params)]
    finally:
        conn.close()


def median_for(city: str, keyword: str | None) -> float | None:
    """给评分引擎用的 P50：样本不足直接返回 None，让评分退回「绝对水平粗判」。"""
    values = [v for v in (_monthly(r) for r in _rows(city or None, keyword or None)) if v]
    if len(values) < MIN_SAMPLE:
        return None
    return statistics.median(values)


def salary_stats(city: str | None = None, keyword: str | None = None) -> dict:
    rows = _rows(city, keyword)
    values = sorted(v for v in (_monthly(r) for r in rows) if v)
    n = len(values)
    result = {
        "city": city or "全部",
        "keyword": keyword,
        "sample": n,
        "enough": n >= MIN_SAMPLE,
        "min": int(values[0]) if values else None,
        "max": int(values[-1]) if values else None,
    }
    if result["enough"]:
        q = statistics.quantiles(values, n=4, method="inclusive")
        result.update(
            p25=int(q[0]),
            p50=int(statistics.median(values)),
            p75=int(q[2]),
        )
    return result


def skill_ranking(city: str | None = None, limit: int = 20) -> list[dict]:
    counter: Counter[str] = Counter()
    total = 0
    for row in _rows(city, None):
        total += 1
        for skill in extract_skills(row.get("title"), row.get("skills"), row.get("jd_text")):
            counter[skill] += 1
    return [
        {"skill": name, "count": count, "share": round(count / total, 3) if total else 0}
        for name, count in counter.most_common(limit)
    ]


def summary() -> dict:
    """行情页一次性要的东西。"""
    conn = connect()
    conn.row_factory = lambda cur, row: dict(zip([c[0] for c in cur.description], row))
    try:
        groups = [
            dict(r)
            for r in conn.execute(
                "SELECT city, source_keyword AS keyword, COUNT(*) AS n FROM job WHERE is_active = 1"
                " GROUP BY city, source_keyword ORDER BY n DESC"
            )
        ]
    finally:
        conn.close()

    stats = [
        salary_stats(g["city"], g["keyword"]) for g in groups[:12]
    ]
    return {
        "groups": groups,
        "salary": stats,
        "skills": skill_ranking(None, 20),
        "min_sample": MIN_SAMPLE,
    }