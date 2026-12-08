"""评分主流程：十维 → 轴内归一化 → 总分 → 分档 → 落库。

纯函数打头阵，落库放最后，所以同一份输入永远得到同一个分。
改权重 / 改底薪后必须显式重算（POST /api/scores/recalc），旧分进 job_score_history。
"""

import json
from datetime import datetime

from ..db.conn import connect
from . import market
from .dims import AXIS_A, AXIS_B, DEFAULT_WEIGHTS, detect_redlines, evaluate, offtrack_reason
from .skills import extract_skills

GRADE_LINES = (("S", 82.0), ("A", 72.0), ("B", 60.0), ("C", 45.0))

DEFAULT_TRACK = {
    "name": "Python 开发",
    "city": "重庆",
    "keyword": "python",
    # 不预设底薪：随便填个 12000 会把六成岗位一票否决，红线必须由用户自己定
    "salary_floor": None,
    "axis_ratio": 0.5,
}


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---------------- 方向（track） ----------------


def ensure_default_track() -> dict:
    """没有任何方向时建一个默认的，否则评分没有参照系。"""
    conn = connect()
    conn.row_factory = lambda cur, row: dict(zip([c[0] for c in cur.description], row))
    try:
        row = conn.execute("SELECT * FROM job_track WHERE is_active = 1 ORDER BY id LIMIT 1").fetchone()
        if row:
            return row
        ts = now_text()
        cur = conn.execute(
            "INSERT INTO job_track (name, city, keyword, salary_floor, weights, axis_ratio, redlines, is_active, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)",
            (
                DEFAULT_TRACK["name"],
                DEFAULT_TRACK["city"],
                DEFAULT_TRACK["keyword"],
                DEFAULT_TRACK["salary_floor"],
                json.dumps({}, ensure_ascii=False),
                DEFAULT_TRACK["axis_ratio"],
                json.dumps(["外包/人力/驻场", "低于期望底薪"], ensure_ascii=False),
                ts,
                ts,
            ),
        )
        conn.commit()
        return conn.execute("SELECT * FROM job_track WHERE id = ?", (cur.lastrowid,)).fetchone()
    finally:
        conn.close()


# ---------------- 分数计算（纯函数） ----------------


def _axis_score(dims: dict, keys, weights: dict) -> tuple[float | None, float, float]:
    """返回（轴原始得分, 已知权重和, 权重总和）。0 星/未知一律不进分子分母。"""
    numerator = denominator = total_weight = 0.0
    for key in keys:
        weight = float(weights.get(key, 1.0))
        total_weight += weight
        stars = dims[key]["stars"]
        if stars is None:
            continue
        numerator += stars * weight
        denominator += 5.0 * weight
    if denominator == 0:
        return None, 0.0, total_weight
    return numerator / denominator * 100, denominator / 5.0, total_weight


def _shrink(raw: float | None, known: float, total: float) -> float | None:
    """按覆盖率向 50 分收缩。

    光做轴内重归一化会有一个副作用：某个轴只剩 2 维有证据时，这两维稍好就能拿 90 分，
    而那 90 分其实是"剩下 3 维没看见"换来的。收缩把这份不确定性摊回去——
    证据越少，分数越贴近中性 50。
    """
    if raw is None or total == 0:
        return None
    coverage = known / total
    return 50 + (raw - 50) * coverage


def grade_of(total: float, evidence_rate: float, redlines: list[str]) -> str:
    if redlines:
        return "D"
    grade = "D"
    for name, line in GRADE_LINES:
        if total >= line:
            grade = name
            break
    # 证据不足时不许给 S：数据都没看到就满分，是自欺
    if evidence_rate < 0.5 and grade == "S":
        grade = "A"
    return grade


def score_job(job: dict, track: dict, market_p50: float | None, days_old: int | None) -> dict:
    weights = {**DEFAULT_WEIGHTS}
    try:
        weights.update(json.loads(track.get("weights") or "{}"))
    except (ValueError, TypeError):
        pass

    skills = extract_skills(job.get("title"), job.get("skills"), job.get("jd_text"))
    ctx = {"track": track, "skills": skills, "market_p50": market_p50, "days_old": days_old}

    dims = evaluate(job, ctx)
    redlines = detect_redlines(job, track)

    axis_a_raw, known_a, total_a = _axis_score(dims, AXIS_A, weights)
    axis_b_raw, known_b, total_b = _axis_score(dims, AXIS_B, weights)
    evidence_rate = (known_a + known_b) / (total_a + total_b) if (total_a + total_b) else 0.0

    axis_a = _shrink(axis_a_raw, known_a, total_a)
    axis_b = _shrink(axis_b_raw, known_b, total_b)

    ratio = float(track.get("axis_ratio") or 0.5)
    if axis_a is not None and axis_b is not None:
        total = axis_a * ratio + axis_b * (1 - ratio)
    elif axis_a is not None:
        total = axis_a
    elif axis_b is not None:
        total = axis_b
    else:
        total = 0.0

    penalty = 20.0 if redlines else 0.0

    # 跑题岗位（"python 课程销售"这种）：薪资、公司、行业都可能很好看，
    # 但方向错了就是错了，扣分 + 顶格 C，保证它挤不进推荐区。
    off_track = offtrack_reason(job, track)
    flags: list[str] = []
    if off_track:
        penalty += 10.0
        flags.append(f"方向不符：{off_track}")

    total = max(0.0, min(100.0, total - penalty))
    if off_track:
        total = min(total, 59.0)

    return {
        "total": round(total, 1),
        "grade": grade_of(total, evidence_rate, redlines),
        "axis_a": None if axis_a is None else round(axis_a, 1),
        "axis_b": None if axis_b is None else round(axis_b, 1),
        "penalty": penalty,
        "dims": dims,
        "evidence_rate": round(evidence_rate, 3),
        "redlines": redlines,
        "flags": flags,
    }


# ---------------- 批量重算 ----------------


def recalc_all(track_id: int | None = None) -> dict:
    track = ensure_default_track() if track_id is None else _get_track(track_id)
    if not track:
        raise ValueError("求职方向不存在")

    conn = connect()
    conn.row_factory = lambda cur, row: dict(zip([c[0] for c in cur.description], row))
    try:
        jobs = [dict(r) for r in conn.execute("SELECT * FROM job ORDER BY id")]
        today = datetime.now().date()

        # 公司主页补过的资料挂到每条岗位上，稳定性/团队资源维度才有工商证据可看
        companies = {r["company_key"]: dict(r) for r in conn.execute("SELECT * FROM company")}
        for job in jobs:
            job["_company"] = companies.get(job.get("company_key") or "")

        # 行情分位数按「城市 + 来源关键词」算，样本不足 20 时返回 None（不瞎猜）
        p50_cache: dict[tuple[str, str], float | None] = {}
        results = []
        for job in jobs:
            key = (job.get("city") or "", job.get("source_keyword") or track.get("keyword") or "")
            if key not in p50_cache:
                p50_cache[key] = market.median_for(key[0], key[1])
            days_old = None
            if job.get("first_seen_at"):
                try:
                    days_old = (today - datetime.strptime(job["first_seen_at"][:10], "%Y-%m-%d").date()).days
                except ValueError:
                    days_old = None
            results.append((job["id"], score_job(job, track, p50_cache[key], days_old)))

        ts = now_text()
        for job_id, result in results:
            old = conn.execute(
                "SELECT total, grade, dims FROM job_score WHERE job_id = ? AND track_id = ?",
                (job_id, track["id"]),
            ).fetchone()
            conn.execute(
                "INSERT INTO job_score (job_id, track_id, total, grade, axis_a, axis_b, penalty, dims, evidence_rate, computed_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(job_id, track_id) DO UPDATE SET"
                " total = excluded.total, grade = excluded.grade, axis_a = excluded.axis_a,"
                " axis_b = excluded.axis_b, penalty = excluded.penalty, dims = excluded.dims,"
                " evidence_rate = excluded.evidence_rate, computed_at = excluded.computed_at",
                (
                    job_id,
                    track["id"],
                    result["total"],
                    result["grade"],
                    result["axis_a"],
                    result["axis_b"],
                    result["penalty"],
                    json.dumps({"dims": result["dims"], "redlines": result["redlines"], "flags": result["flags"]}, ensure_ascii=False),
                    result["evidence_rate"],
                    ts,
                ),
            )
            if old and (old["total"] != result["total"] or old["grade"] != result["grade"]):
                conn.execute(
                    "INSERT INTO job_score_history (job_id, track_id, total, grade, dims, reason, computed_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (job_id, track["id"], old["total"], old["grade"], old["dims"], "重算覆盖", ts),
                )
        conn.commit()

        grades: dict[str, int] = {}
        for _, result in results:
            grades[result["grade"]] = grades.get(result["grade"], 0) + 1

        return {
            "track": {"id": track["id"], "name": track["name"]},
            "scored": len(results),
            "grades": grades,
            "avg_total": round(sum(r["total"] for _, r in results) / len(results), 1) if results else 0,
            "avg_evidence": round(sum(r["evidence_rate"] for _, r in results) / len(results), 3) if results else 0,
        }
    finally:
        conn.close()


def _get_track(track_id: int) -> dict | None:
    conn = connect()
    conn.row_factory = lambda cur, row: dict(zip([c[0] for c in cur.description], row))
    try:
        return conn.execute("SELECT * FROM job_track WHERE id = ?", (track_id,)).fetchone()
    finally:
        conn.close()