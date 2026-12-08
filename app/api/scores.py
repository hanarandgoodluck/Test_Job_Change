"""评分与求职方向接口。"""

from flask import Blueprint, request

from ..common.response import fail, ok
from ..db.conn import connect
from ..engine import dedup, score

bp = Blueprint("scores", __name__)


def _rows(sql: str, params: tuple = ()) -> list[dict]:
    conn = connect()
    conn.row_factory = lambda cur, row: dict(zip([c[0] for c in cur.description], row))
    try:
        return [dict(r) for r in conn.execute(sql, params)]
    finally:
        conn.close()


@bp.get("/tracks")
def list_tracks():
    return ok({"items": _rows("SELECT * FROM job_track ORDER BY id")})


@bp.post("/tracks")
def create_track():
    body = request.get_json(silent=True) or {}
    name = (body.get("name") or "").strip()
    if not name:
        return fail("方向名称不能为空")

    conn = connect()
    try:
        cur = conn.execute(
            "INSERT INTO job_track (name, city, keyword, salary_floor, weights, axis_ratio, redlines, is_active, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, '{}', ?, '[]', 1, datetime('now','localtime'), datetime('now','localtime'))",
            (
                name,
                (body.get("city") or "重庆").strip(),
                (body.get("keyword") or "").strip(),
                int(body.get("salary_floor") or 0) or None,
                float(body.get("axis_ratio") or 0.5),
            ),
        )
        conn.commit()
        return ok({"id": cur.lastrowid})
    finally:
        conn.close()


@bp.put("/tracks/<int:track_id>")
def update_track(track_id: int):
    body = request.get_json(silent=True) or {}
    fields = {}
    for key in ("name", "city", "keyword"):
        if key in body:
            fields[key] = (body.get(key) or "").strip() or None
    if "salary_floor" in body:
        raw = body.get("salary_floor")
        try:
            fields["salary_floor"] = int(raw) if raw not in (None, "", 0, "0") else None
        except (TypeError, ValueError):
            return fail("期望底薪必须是整数")
    if "axis_ratio" in body:
        try:
            ratio = float(body.get("axis_ratio"))
        except (TypeError, ValueError):
            return fail("权重占比必须是数字")
        fields["axis_ratio"] = max(0.0, min(1.0, ratio))

    if not fields:
        return fail("没有要更新的字段")

    sets = ", ".join(f"{k} = ?" for k in fields)
    conn = connect()
    try:
        conn.execute(
            f"UPDATE job_track SET {sets}, updated_at = datetime('now','localtime') WHERE id = ?",
            [*fields.values(), track_id],
        )
        conn.commit()
    finally:
        conn.close()
    return ok({"id": track_id})


@bp.post("/scores/recalc")
def recalc():
    body = request.get_json(silent=True) or {}
    track_id = body.get("track_id")
    try:
        result = score.recalc_all(int(track_id) if track_id else None)
    except ValueError as exc:
        return fail(str(exc))

    group = dedup.rebuild_groups()
    return ok({**result, "dedup": group})


@bp.get("/scores/<int:job_id>")
def get_score(job_id: int):
    rows = _rows(
        "SELECT s.*, t.name AS track_name FROM job_score s"
        " LEFT JOIN job_track t ON t.id = s.track_id WHERE s.job_id = ? ORDER BY s.track_id",
        (job_id,),
    )
    if not rows:
        return fail("该岗位还没有评分，先跑一次重算", code=404, http_status=404)
    return ok({"items": rows})