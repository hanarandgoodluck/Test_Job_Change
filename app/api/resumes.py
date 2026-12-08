"""简历中心接口（纯本地，不调用任何模型）。"""

from pathlib import Path

from flask import Blueprint, request

from ..common.response import fail, ok
from ..db.conn import connect
from ..engine import docimport
from ..engine import resume as resume_engine

bp = Blueprint("resumes", __name__)


def _target_jobs(city: str, keyword: str, limit: int) -> list[dict]:
    """挑出拿来对照的 JD：有 JD 正文的在招岗位，按城市和关键词收窄。"""
    sql = (
        "SELECT id, title, company, city, skills, jd_text FROM job "
        "WHERE is_active = 1 AND jd_text IS NOT NULL AND length(trim(jd_text)) > 30"
    )
    params: list = []
    if city:
        sql += " AND city LIKE ?"
        params.append(f"%{city}%")
    if keyword:
        sql += " AND (title LIKE ? OR jd_text LIKE ? OR source_keyword LIKE ?)"
        like = f"%{keyword}%"
        params.extend([like, like, like])
    sql += " ORDER BY last_seen_at DESC, id DESC LIMIT ?"
    params.append(limit)

    conn = connect()
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(row) for row in rows]


@bp.get("/resumes")
def list_resumes():
    items = resume_engine.list_resumes()
    return ok({"items": items, "total": len(items)})


@bp.get("/resumes/<int:resume_id>")
def get_resume(resume_id: int):
    item = resume_engine.get_resume(resume_id)
    if not item:
        return fail("这份简历不存在")
    return ok(item)


@bp.post("/resumes")
def create_resume():
    body = request.get_json(silent=True) or {}
    name = (body.get("name") or "").strip()
    raw_text = body.get("raw_text") or ""
    if not name:
        return fail("给这份简历起个名字，比如「母版 2026-12」")
    if len(raw_text.strip()) < 20:
        return fail("简历正文太短了，先把内容粘进来")
    resume_id = resume_engine.create_resume(name, raw_text, bool(body.get("is_master")))
    return ok({"id": resume_id, "resume": resume_engine.get_resume(resume_id)})


@bp.put("/resumes/<int:resume_id>")
def update_resume(resume_id: int):
    if not resume_engine.get_resume(resume_id):
        return fail("这份简历不存在")
    body = request.get_json(silent=True) or {}
    if body.get("name") is not None and not (body.get("name") or "").strip():
        return fail("名字不能为空")
    ok_flag = resume_engine.update_resume(
        resume_id,
        name=body.get("name"),
        raw_text=body.get("raw_text"),
        is_master=body.get("is_master"),
    )
    if not ok_flag:
        return fail("没有可更新的字段")
    return ok({"resume": resume_engine.get_resume(resume_id)})


@bp.delete("/resumes/<int:resume_id>")
def delete_resume(resume_id: int):
    if not resume_engine.delete_resume(resume_id):
        return fail("这份简历不存在")
    return ok({"deleted": resume_id})


@bp.post("/resumes/import")
def import_resume():
    """上传 .docx / .pdf / .txt，只把文字读出来，不入库——前端带出草稿让人先看一眼。"""
    file = request.files.get("file")
    if file is None or not (file.filename or "").strip():
        return fail("没有收到文件")
    data = file.read()
    try:
        result = docimport.extract(file.filename, data)
    except docimport.DocumentError as exc:
        return fail(str(exc))
    except Exception as exc:  # 兜底：解析库抛什么都别让页面挂掉
        return fail(f"读这个文件时出错：{type(exc).__name__}")

    parsed = resume_engine.parse(result["text"])
    result["skills"] = parsed["skills"]
    result["sections"] = [{"key": s["key"], "title": s["title"], "chars": s["chars"]} for s in parsed["sections"]]
    result["suggest_name"] = Path(file.filename).stem[:40]
    return ok(result)


@bp.get("/resumes/<int:resume_id>/gap")
def resume_gap(resume_id: int):
    """拿这份简历去对照一批真实 JD，看覆盖率与缺口。"""
    item = resume_engine.get_resume(resume_id)
    if not item:
        return fail("这份简历不存在")

    city = (request.args.get("city") or "").strip()
    keyword = (request.args.get("keyword") or "").strip()
    try:
        limit = int(request.args.get("limit") or 60)
    except ValueError:
        return fail("limit 得是数字")
    limit = max(5, min(limit, 200))

    jobs = _target_jobs(city, keyword, limit)
    result = resume_engine.gap(item["skills"], jobs)
    result.update(
        {
            "resume": {"id": item["id"], "name": item["name"]},
            "filter": {"city": city, "keyword": keyword, "limit": limit},
        }
    )
    return ok(result)