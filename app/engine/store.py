"""库里所有写操作集中在这里。

采集线程和 Flask 请求线程都会调，所以每个函数自己开连接、短事务、
不碰 flask.g —— 避免把请求上下文带进后台线程。
"""

import json
import re
import time
from collections import Counter
from contextlib import contextmanager
from typing import Any

from ..db.conn import connect
from .normalize import now_text

# 进度写库节流：同一任务 1 秒内最多写一次，避免把 WAL 刷爆
_touch_state: dict[int, tuple[float, str]] = {}


@contextmanager
def _tx():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ---------------- 岗位 ----------------


def upsert_job(row: dict) -> str:
    """写入或更新岗位，返回 'created' 或 'updated'。

    唯一键是 (platform, platform_job_id)；更新时不覆盖 first_seen_at。
    """
    cols = [
        "platform",
        "platform_job_id",
        "url",
        "title",
        "company",
        "company_key",
        "salary_min",
        "salary_max",
        "salary_months",
        "salary_text",
        "city",
        "district",
        "exp_req",
        "edu_req",
        "skills",
        "jd_text",
        "detail_fetched_at",
        "publish_at",
        "source_keyword",
        "first_seen_at",
        "last_seen_at",
        "is_active",
        "raw_hash",
        "content_hash",
        "created_at",
        "updated_at",
    ]

    with _tx() as conn:
        exists = conn.execute(
            "SELECT 1 FROM job WHERE platform = ? AND platform_job_id = ?",
            (row["platform"], row["platform_job_id"]),
        ).fetchone()

        placeholders = ", ".join("?" for _ in cols)
        skip = ("platform", "platform_job_id", "first_seen_at", "created_at", "detail_fetched_at")
        parts = [f"{c} = excluded.{c}" for c in cols if c not in skip]
        # 只在还没有值时补：列表采集重跑不该把已有的详情时间覆盖掉
        parts.append("detail_fetched_at = COALESCE(job.detail_fetched_at, excluded.detail_fetched_at)")
        updates = ", ".join(parts)
        sql = (
            f"INSERT INTO job ({', '.join(cols)}) VALUES ({placeholders}) "
            f"ON CONFLICT(platform, platform_job_id) DO UPDATE SET {updates}"
        )
        conn.execute(sql, [row.get(c) for c in cols])

    return "updated" if exists else "created"


def count_jobs() -> int:
    with _tx() as conn:
        return conn.execute("SELECT COUNT(*) FROM job").fetchone()[0]


def list_jobs_needing_detail(limit: int = 20, platform: str | None = None) -> list[dict]:
    """取还没抓过详情的岗位，评分高的先补——时间是有限的，先看值得看的。

    platform 用来隔离平台：四个平台的详情页结构不同，不能拿 Boss 的适配器去开
    智联的链接。
    """
    where = "j.detail_fetched_at IS NULL AND j.detail_note IS NULL AND j.url != '' AND j.is_active = 1"
    params: list = []
    if platform:
        where += " AND j.platform = ?"
        params.append(platform)
    params.append(max(1, limit))

    with _tx() as conn:
        rows = conn.execute(
            "SELECT j.id, j.url, j.title, j.platform, j.skills,"
            " (SELECT s.total FROM job_score s WHERE s.job_id = j.id ORDER BY s.track_id LIMIT 1) AS score_total"
            " FROM job j"
            f" WHERE {where}"
            " ORDER BY (SELECT s.total FROM job_score s WHERE s.job_id = j.id ORDER BY s.track_id LIMIT 1) IS NULL,"
            "          (SELECT s.total FROM job_score s WHERE s.job_id = j.id ORDER BY s.track_id LIMIT 1) DESC,"
            "          j.id"
            " LIMIT ?",
            tuple(params),
        ).fetchall()
    return [dict(r) for r in rows]


def detail_progress(platform: str | None = None) -> dict:
    """详情补全进度。带 platform 时只算该平台——四平台混在一起的进度条没意义。"""
    extra, params = ("", ())
    if platform:
        extra, params = (" AND platform = ?", (platform,))
    with _tx() as conn:
        done = conn.execute(
            "SELECT COUNT(*) FROM job WHERE detail_fetched_at IS NOT NULL" + extra, params
        ).fetchone()[0]
        total = conn.execute(
            "SELECT COUNT(*) FROM job WHERE url != '' AND detail_note IS NULL" + extra, params
        ).fetchone()[0]
        failed = conn.execute(
            "SELECT COUNT(*) FROM job WHERE detail_note IS NOT NULL" + extra, params
        ).fetchone()[0]
    return {"done": done, "total": total, "pending": max(0, total - done), "failed": failed}


def mark_detail_failed(job_id: int, note: str) -> None:
    """详情页打不开/岗位已下线：记一笔原因，不再反复重试。

    不写 detail_fetched_at —— 那列代表「已经拿到 JD」，写上去就是把失败说成成功。
    """
    with _tx() as conn:
        conn.execute(
            "UPDATE job SET detail_note = ?, updated_at = ? WHERE id = ?",
            ((note or "")[:300], now_text(), job_id),
        )


def update_job_detail(job_id: int, data: dict) -> None:
    """写详情页字段。技能取并集，不覆盖列表卡片已有的标签。"""
    with _tx() as conn:
        row = conn.execute("SELECT skills FROM job WHERE id = ?", (job_id,)).fetchone()
        old_skills: list[str] = []
        if row and row["skills"]:
            try:
                old_skills = json.loads(row["skills"])
            except (ValueError, TypeError):
                old_skills = []
        merged: list[str] = []
        for item in [*old_skills, *(data.get("skills") or [])]:
            item = (item or "").strip()
            if item and item not in merged:
                merged.append(item)

        conn.execute(
            "UPDATE job SET jd_text = COALESCE(NULLIF(?, ''), jd_text),"
            " company_intro = COALESCE(NULLIF(?, ''), company_intro),"
            # 三个公司字段同样用 NULLIF 兜一下：智联/猎聘的详情页没有规模与融资，
            # 补它们的时候不能把 Boss 那边已经抓到的规模擦掉
            " company_size = COALESCE(NULLIF(?, ''), company_size),"
            " company_stage = COALESCE(NULLIF(?, ''), company_stage),"
            " company_industry = COALESCE(NULLIF(?, ''), company_industry),"
            " welfare = ?, address = ?, skills = ?, detail_fetched_at = ?, updated_at = ?"
            " WHERE id = ?",
            (
                data.get("jd_text") or "",
                data.get("company_intro") or "",
                data.get("company_size") or "",
                data.get("company_stage") or "",
                data.get("company_industry") or "",
                json.dumps(data.get("welfare") or [], ensure_ascii=False),
                data.get("address") or "",
                json.dumps(merged, ensure_ascii=False),
                now_text(),
                now_text(),
                job_id,
            ),
        )
        if data.get("company_url"):
            conn.execute(
                "UPDATE job SET company_url = ? WHERE id = ?",
                (data["company_url"], job_id),
            )


# ---------------- 公司 ----------------


def list_companies_needing_enrich(limit: int = 10) -> list[dict]:
    """还没补过公司主页的公司，按旗下岗位最高分排序——先补值得看的。"""
    with _tx() as conn:
        rows = conn.execute(
            "SELECT j.company_key, MIN(j.company) AS name, MAX(s.total) AS best_score,"
            "       MIN(j.url) AS sample_job_url, MAX(j.company_url) AS company_url"
            " FROM job j"
            " LEFT JOIN job_score s ON s.job_id = j.id"
            " WHERE j.company_key IS NOT NULL AND j.company_key != ''"
            "   AND NOT EXISTS (SELECT 1 FROM company c"
            "                   WHERE c.company_key = j.company_key"
            "                     AND (c.enriched_at IS NOT NULL OR c.failed_reason IS NOT NULL))"
            " GROUP BY j.company_key"
            " ORDER BY (MAX(s.total) IS NULL), MAX(s.total) DESC, COUNT(j.id) DESC"
            " LIMIT ?",
            (max(1, limit),),
        ).fetchall()
    return [dict(r) for r in rows]


def company_progress() -> dict:
    with _tx() as conn:
        done = conn.execute(
            "SELECT COUNT(DISTINCT c.company_key) FROM company c"
            " JOIN job j ON j.company_key = c.company_key WHERE c.enriched_at IS NOT NULL"
        ).fetchone()[0]
        failed = conn.execute(
            "SELECT COUNT(DISTINCT c.company_key) FROM company c"
            " JOIN job j ON j.company_key = c.company_key"
            " WHERE c.enriched_at IS NULL AND c.failed_reason IS NOT NULL"
        ).fetchone()[0]
        total = conn.execute(
            "SELECT COUNT(DISTINCT company_key) FROM job WHERE company_key IS NOT NULL AND company_key != ''"
        ).fetchone()[0]
    return {"done": done, "total": total, "pending": max(0, total - done - failed), "failed": failed}


def upsert_company(company_key: str, data: dict) -> None:
    cols = [
        "url", "size", "stage", "industry", "intro", "address",
        "founded", "capital", "biz_status", "biz_type", "legal_person",
        "job_count", "boss_count",
    ]
    ts = now_text()
    with _tx() as conn:
        exists = conn.execute(
            "SELECT 1 FROM company WHERE company_key = ?", (company_key,)
        ).fetchone()
        if exists:
            sets = ", ".join(f"{c} = ?" for c in cols)
            conn.execute(
                f"UPDATE company SET {sets}, name = ?, enriched_at = ?, sources = ?,"
                f" failed_reason = NULL WHERE company_key = ?",
                [*(data.get(c) for c in cols), data.get("name") or company_key, ts,
                 json.dumps(["boss"], ensure_ascii=False), company_key],
            )
        else:
            keys = ["company_key", "name", *cols, "enriched_at", "sources"]
            placeholders = ", ".join("?" for _ in keys)
            conn.execute(
                f"INSERT INTO company ({', '.join(keys)}) VALUES ({placeholders})",
                [company_key, data.get("name") or company_key,
                 *(data.get(c) for c in cols), ts,
                 json.dumps(["boss"], ensure_ascii=False)],
            )
        # 同一家公司的所有岗位都记上公司主页，下次不用再从岗位页找
        if data.get("url"):
            conn.execute(
                "UPDATE job SET company_url = ? WHERE company_key = ?", (data["url"], company_key)
            )


def get_company(company_key: str) -> dict | None:
    """岗位详情页要展示的公司档案，没有补过就返回 None，前端就不显示这块。"""
    if not company_key:
        return None
    with _tx() as conn:
        row = conn.execute(
            "SELECT * FROM company WHERE company_key = ?", (company_key,)
        ).fetchone()
    return dict(row) if row else None


def clear_company_url(company_key: str) -> None:
    """抓到的公司页对不上时，把错链接从岗位上抹掉，免得下次直接跳错地方。"""
    with _tx() as conn:
        conn.execute(
            "UPDATE job SET company_url = NULL WHERE company_key = ?", (company_key,)
        )


def mark_company_failed(company_key: str, reason: str) -> None:
    """记一笔失败，避免同一家公司在同一个任务里被反复重试。"""
    ts = now_text()
    with _tx() as conn:
        row = conn.execute(
            "SELECT 1 FROM company WHERE company_key = ?", (company_key,)
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE company SET failed_reason = ?, researched_at = ? WHERE company_key = ?",
                (reason[:200], ts, company_key),
            )
        else:
            conn.execute(
                "INSERT INTO company (company_key, name, failed_reason, sources, researched_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (company_key, company_key, reason[:200],
                 json.dumps(["boss"], ensure_ascii=False), ts),
            )


# ---------------- 公司页 / 公司对比 ----------------


def _median(values: list[float]) -> float | None:
    nums = sorted(values)
    if not nums:
        return None
    mid = len(nums) // 2
    return float(nums[mid]) if len(nums) % 2 else (nums[mid - 1] + nums[mid]) / 2


def _salary_mid(job: dict) -> float | None:
    lo, hi = job.get("salary_min"), job.get("salary_max")
    if lo and hi:
        return (lo + hi) / 2
    return float(lo or hi) if (lo or hi) else None


def _json_list(raw: str | None) -> list[str]:
    try:
        value = json.loads(raw or "[]")
    except (TypeError, ValueError):
        return []
    if not isinstance(value, list):
        return []
    return [str(v).strip() for v in value if str(v).strip()]


# 列表卡片上的标签混着经验/学历/坐班要求，公司页的「技能画像」只留真技能
_TAG_NOISE = re.compile(
    r"^(\d+-\d+年|\d+年|经验不限|在校/应届|应届|\d+天/周|\d+个月|"
    r"本科|大专|硕士|博士|高中|中专/中技|初中|学历不限)$"
)


def _skill_tags(raw: str | None) -> list[str]:
    return [tag for tag in _json_list(raw) if not _TAG_NOISE.match(tag)]


def _company_rollup() -> dict[str, dict]:
    """把岗位、评分、公司档案聚合成「一家一行」。

    本机库只有百来条岗位，用 Python 聚合比在 SQL 里拼窗口函数好读；
    真上量之后要换实现，只改这一个函数，接口与前端都不用动。
    """
    with _tx() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT j.id, j.company_key, j.company, j.title, j.city, j.district, j.url,"
                " j.salary_min, j.salary_max, j.salary_text, j.exp_req, j.edu_req,"
                " j.skills, j.welfare, j.is_active, j.first_seen_at, j.last_seen_at,"
                " j.detail_fetched_at,"
                " (SELECT MAX(s.total) FROM job_score s WHERE s.job_id = j.id) AS score_total,"
                " (SELECT s.grade FROM job_score s WHERE s.job_id = j.id"
                "  ORDER BY s.total DESC LIMIT 1) AS score_grade,"
                " (SELECT s.evidence_rate FROM job_score s WHERE s.job_id = j.id"
                "  ORDER BY s.total DESC LIMIT 1) AS evidence_rate"
                " FROM job j WHERE j.company_key IS NOT NULL AND j.company_key != ''"
            ).fetchall()
        ]
        profiles = {
            r["company_key"]: dict(r)
            for r in conn.execute("SELECT * FROM company").fetchall()
        }

    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(row["company_key"], []).append(row)

    index: dict[str, dict] = {}
    for key, jobs in groups.items():
        p = profiles.get(key, {})
        names = Counter((j["company"] or "").strip() for j in jobs if (j["company"] or "").strip())
        name = (p.get("name") or "").strip()
        if not name or name == key:  # 补全失败的行会把 key 当名字存，退回岗位上的公司名
            name = names.most_common(1)[0][0] if names else key

        scored = [j for j in jobs if j["score_total"] is not None]
        best_job = max(scored, key=lambda j: j["score_total"]) if scored else None
        salaries = [v for v in (_salary_mid(j) for j in jobs) if v]
        cities = Counter((j["city"] or "未知").strip() for j in jobs)
        skills = Counter(s for j in jobs for s in _skill_tags(j.get("skills")))
        welfare = Counter(s for j in jobs for s in _json_list(j.get("welfare")))
        grades = Counter(j["score_grade"] for j in jobs if j["score_grade"])

        index[key] = {
            "key": key,
            "name": name,
            "industry": p.get("industry"),
            "size": p.get("size"),
            "stage": p.get("stage"),
            "url": p.get("url"),
            "address": p.get("address"),
            "founded": p.get("founded"),
            "capital": p.get("capital"),
            "biz_status": p.get("biz_status"),
            "biz_type": p.get("biz_type"),
            "legal_person": p.get("legal_person"),
            "intro": p.get("intro"),
            "boss_job_count": p.get("job_count"),
            "boss_count": p.get("boss_count"),
            "enriched_at": p.get("enriched_at"),
            "failed_reason": p.get("failed_reason"),
            "jobs": len(jobs),
            "active_jobs": sum(1 for j in jobs if j["is_active"]),
            "best_score": round(best_job["score_total"], 1) if best_job else None,
            "avg_score": (
                round(sum(j["score_total"] for j in scored) / len(scored), 1) if scored else None
            ),
            "best_grade": best_job["score_grade"] if best_job else None,
            "grade_counts": dict(grades),
            "salary_p50": _median(salaries),
            "salary_min": min((j["salary_min"] for j in jobs if j["salary_min"]), default=None),
            "salary_max": max((j["salary_max"] for j in jobs if j["salary_max"]), default=None),
            "salary_sample": len(salaries),
            "cities": [{"name": k, "count": v} for k, v in cities.most_common()],
            "skills": [{"name": k, "count": v} for k, v in skills.most_common(30)],
            "welfare": [{"name": k, "count": v} for k, v in welfare.most_common(20)],
            "first_seen_at": min((j["first_seen_at"] for j in jobs if j["first_seen_at"]), default=None),
            "last_seen_at": max((j["last_seen_at"] for j in jobs if j["last_seen_at"]), default=None),
            "_jobs": jobs,
        }
    return index


def _public_company(agg: dict, with_intro: bool = False) -> dict:
    """去掉下划线开头的内部字段；列表页不需要动辄上千字的公司简介。"""
    out = {k: v for k, v in agg.items() if not k.startswith("_")}
    if not with_intro:
        out.pop("intro", None)
    return out


def list_companies(
    keyword: str | None = None,
    industry: str | None = None,
    sort: str = "score",
    page: int = 1,
    size: int = 20,
    only_enriched: bool = False,
):
    """公司清单：一家一行，按最高分 / 薪资中位 / 岗位数 / 名称排序。"""
    index = _company_rollup()
    all_items = list(index.values())

    best_scores = [c["best_score"] for c in all_items if c["best_score"] is not None]
    industries = Counter(c["industry"] for c in all_items if c["industry"])
    summary = {
        "companies": len(all_items),
        "enriched": sum(1 for c in all_items if c["enriched_at"]),
        "failed": sum(1 for c in all_items if c["failed_reason"] and not c["enriched_at"]),
        "with_jobs": sum(1 for c in all_items if c["jobs"]),
        "avg_best": round(sum(best_scores) / len(best_scores), 1) if best_scores else None,
        "industries": [{"name": k, "count": v} for k, v in industries.most_common(12)],
    }

    items = all_items
    if keyword:
        kw = keyword.strip().casefold()
        items = [c for c in items if kw in (c["name"] or "").casefold() or kw in c["key"].casefold()]
    if industry:
        items = [c for c in items if c["industry"] == industry]
    if only_enriched:
        items = [c for c in items if c["enriched_at"]]

    if sort == "salary":
        items.sort(key=lambda c: (c["salary_p50"] is None, -(c["salary_p50"] or 0), c["name"]))
    elif sort == "jobs":
        items.sort(key=lambda c: (-c["active_jobs"], -c["jobs"], c["best_score"] is None, -(c["best_score"] or 0)))
    elif sort == "name":
        items.sort(key=lambda c: c["name"])
    else:
        items.sort(key=lambda c: (c["best_score"] is None, -(c["best_score"] or 0), -c["jobs"]))

    total = len(items)
    start = max(0, (page - 1) * size)
    return total, [_public_company(c) for c in items[start : start + size]], summary


def get_company_page(key: str) -> dict | None:
    """公司档案：工商信息 + 评分/薪资汇总 + 旗下岗位。"""
    agg = _company_rollup().get(key)
    if not agg:
        return None

    jobs = sorted(
        agg["_jobs"],
        key=lambda j: (j["score_total"] is None, -(j["score_total"] or 0), j["first_seen_at"] or ""),
    )
    data = _public_company(agg, with_intro=True)
    data["job_list"] = [
        {
            "id": j["id"],
            "title": j["title"],
            "url": j["url"],
            "salary_text": j["salary_text"],
            "salary_min": j["salary_min"],
            "salary_max": j["salary_max"],
            "city": j["city"],
            "district": j["district"],
            "exp_req": j["exp_req"],
            "edu_req": j["edu_req"],
            "score_total": j["score_total"],
            "score_grade": j["score_grade"],
            "evidence_rate": j["evidence_rate"],
            "first_seen_at": j["first_seen_at"],
            "detail_fetched_at": j["detail_fetched_at"],
        }
        for j in jobs
    ]
    return data


def compare_companies(keys: list[str]) -> tuple[list[dict], list[str], list[str]]:
    """并排对比 2~4 家。只做陈列，不做加权合成——权重是主观的，让人自己判断。"""
    index = _company_rollup()
    companies: list[dict] = []
    missing: list[str] = []

    for key in keys:
        agg = index.get(key)
        if not agg:
            missing.append(key)
            continue
        data = _public_company(agg, with_intro=True)
        samples = sorted(
            agg["_jobs"],
            key=lambda j: (j["score_total"] is None, -(j["score_total"] or 0)),
        )[:3]
        data["job_samples"] = [j["title"] for j in samples]
        companies.append(data)

    shared: list[str] = []
    if len(companies) > 1:
        sets = [set(s["name"] for s in c["skills"]) for c in companies]
        shared = sorted(set.intersection(*sets))[:12]

    return companies, missing, shared


def list_jobs(
    page: int = 1,
    size: int = 20,
    platform: str | None = None,
    keyword: str | None = None,
    sort: str = "score",
):
    where, params = ["1 = 1"], []
    if platform:
        where.append("platform = ?")
        params.append(platform)
    if keyword:
        where.append("(title LIKE ? OR company LIKE ?)")
        params.extend([f"%{keyword}%", f"%{keyword}%"])
    clause = " AND ".join(where)

    score_cols = (
        " (SELECT s.total FROM job_score s WHERE s.job_id = j.id ORDER BY s.track_id LIMIT 1) AS score_total,"
        " (SELECT s.grade FROM job_score s WHERE s.job_id = j.id ORDER BY s.track_id LIMIT 1) AS score_grade,"
        " (SELECT s.evidence_rate FROM job_score s WHERE s.job_id = j.id ORDER BY s.track_id LIMIT 1) AS evidence_rate,"
        " (SELECT COUNT(*) FROM job_dup_group g WHERE g.group_key ="
        "   (SELECT g2.group_key FROM job_dup_group g2 WHERE g2.job_id = j.id)) AS dup_count"
    )
    order = (
        "score_total IS NULL, score_total DESC, first_seen_at DESC"
        if sort == "score"
        else "id DESC"
    )

    offset = max(0, (page - 1) * size)
    with _tx() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM job WHERE {clause}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT j.*, {score_cols} FROM job j WHERE {clause} ORDER BY {order} LIMIT ? OFFSET ?",
            [*params, size, offset],
        ).fetchall()
    return total, [dict(r) for r in rows]


def get_job(job_id: int) -> dict | None:
    with _tx() as conn:
        row = conn.execute(
            "SELECT j.*,"
            " (SELECT s.total FROM job_score s WHERE s.job_id = j.id ORDER BY s.track_id LIMIT 1) AS score_total,"
            " (SELECT s.grade FROM job_score s WHERE s.job_id = j.id ORDER BY s.track_id LIMIT 1) AS score_grade,"
            " (SELECT s.dims FROM job_score s WHERE s.job_id = j.id ORDER BY s.track_id LIMIT 1) AS dims,"
            " (SELECT s.evidence_rate FROM job_score s WHERE s.job_id = j.id ORDER BY s.track_id LIMIT 1) AS evidence_rate"
            " FROM job j WHERE j.id = ?",
            (job_id,),
        ).fetchone()
    return dict(row) if row else None


# ---------------- 任务 ----------------


def create_task(task_type: str, platform: str, payload: dict[str, Any], track_id: int | None = None) -> int:
    ts = now_text()
    with _tx() as conn:
        cur = conn.execute(
            "INSERT INTO task (type, platform, track_id, status, progress, message, payload, created_at, updated_at)"
            " VALUES (?, ?, ?, 'pending', 0, '排队中…', ?, ?, ?)",
            (task_type, platform, track_id, json.dumps(payload, ensure_ascii=False), ts, ts),
        )
        return int(cur.lastrowid)


def update_task(task_id: int, **fields) -> None:
    if not fields:
        return
    fields["updated_at"] = now_text()
    sets = ", ".join(f"{k} = ?" for k in fields)
    with _tx() as conn:
        conn.execute(f"UPDATE task SET {sets} WHERE id = ?", [*fields.values(), task_id])
    if "message" in fields or "progress" in fields:
        _touch_state.pop(task_id, None)


def touch_task(task_id: int, progress: int, message: str, force: bool = False) -> None:
    """进度节流写入：同一条消息且距上次不足 0.8 秒就跳过。"""
    now = time.time()
    last = _touch_state.get(task_id)
    if not force and last and last[1] == message and now - last[0] < 0.8:
        return
    _touch_state[task_id] = (now, message)
    update_task(task_id, progress=progress, message=message)


def get_task(task_id: int) -> dict | None:
    with _tx() as conn:
        row = conn.execute("SELECT * FROM task WHERE id = ?", (task_id,)).fetchone()
    return dict(row) if row else None


def list_tasks(limit: int = 10) -> list[dict]:
    with _tx() as conn:
        rows = conn.execute(
            "SELECT * FROM task ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]