"""简历：本地拆解 + 与真实 JD 的技能缺口对照。

这里**不接任何大模型**，全部是本地规则 + 词库统计：
- 拆解只认简历里常见的中文小标题（「工作经历」「项目经验」这类），拆不出来的
  整段留在「未归类」里，不猜；
- 技能只认 `app/engine/skills.py` 那张约 70 条的词库，词库没有的不算缺口——
  换言之，「没提示缺」不等于「不缺」，只是没在这个范围内出现；
- 缺口是「这批 JD 里有几个提到了它」，是频次统计，不是 fit 分。

一句话：它告诉你**市场在要什么、你写了什么、差在哪几个词上**，
不替你写简历，也不评估简历好坏。
"""

from __future__ import annotations

import re
from datetime import datetime

from ..db.conn import connect
from . import skills as skill_lib

# 小标题规则：(key, 展示名, 别名)。顺序即优先级，"工作经历" 要比"经历"先匹配上。
SECTION_RULES: list[tuple[str, str, tuple[str, ...]]] = [
    ("basic", "基本信息", ("基本信息", "个人信息", "个人资料", "联系方式")),
    ("intent", "求职意向", ("求职意向", "期望岗位", "期望职位", "职业目标", "意向岗位")),
    ("summary", "个人简介", ("个人简介", "个人总结", "自我评价", "个人优势", "自我介绍", "简介")),
    ("skills", "专业技能", ("专业技能", "技能清单", "技能特长", "技术栈", "掌握技能", "技能")),
    ("work", "工作经历", ("工作经历", "工作经验", "工作履历", "职业经历", "实习经历")),
    ("project", "项目经历", ("项目经历", "项目经验", "主要项目", "项目")),
    ("edu", "教育背景", ("教育背景", "教育经历", "学习经历", "学历背景")),
    ("cert", "证书奖项", ("证书", "奖项", "荣誉", "资质", "获奖情况")),
]

_OTHER_KEY = "other"
_OTHER_TITLE = "未归类"

# 行首常见的序号/装饰：一、 (一) 1. 1、 - * ## 【】
_PREFIX_RE = re.compile(r"^\s*(?:[#>*\-–—•]+\s*)?(?:[一二三四五六七八九十]+[、.．)）]|[(（][一二三四五六七八九十\d]+[)）]|\d+[、.．)）]|【|\[)\s*")
_DECOR_RE = re.compile(r"[【】\[\]《》<>:：\-—_=*#\s]+")
_PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_YEAR_RE = re.compile(r"(\d{1,2})\s*年(?:以上)?(?:工作|开发|测试|相关)?经验")


def _heading_of(line: str) -> tuple[str, str] | None:
    """这一行是不是小标题。返回 (key, 展示名) 或 None。

    判断收得很紧：去掉序号装饰后长度 ≤ 12、且整行基本就是那个词（允许后缀冒号）。
    宁可漏认一个标题，也不要把正文里"负责项目管理工作"这种句子切成标题。
    """
    raw = line.strip()
    if not raw or len(raw) > 16:
        return None
    text = _DECOR_RE.sub("", _PREFIX_RE.sub("", raw))
    if not text or len(text) > 12:
        return None
    for key, title, aliases in SECTION_RULES:
        for alias in aliases:
            if text == alias or (alias in text and len(text) - len(alias) <= 2):
                return key, title
    return None


def split_sections(raw_text: str) -> list[dict]:
    """按小标题切板块。同一 key 出现多次会合并（有人把两段工作经历分开放）。"""
    empty = {"key": _OTHER_KEY, "title": _OTHER_TITLE, "text": "", "lines": 0, "chars": 0}
    buckets: dict[str, dict] = {_OTHER_KEY: dict(empty)}
    order: list[str] = [_OTHER_KEY]
    current = _OTHER_KEY

    for line in (raw_text or "").splitlines():
        hit = _heading_of(line)
        if hit:
            key, title = hit
            if key not in buckets:
                buckets[key] = {"key": key, "title": title, "text": "", "lines": 0, "chars": 0}
                order.append(key)
            current = key
            continue
        buckets[current]["text"] += line + "\n"

    sections = []
    for key in order:
        bucket = buckets[key]
        if not bucket["text"].strip():
            continue
        bucket["text"] = bucket["text"].strip()
        bucket["lines"] = len(bucket["text"].splitlines())
        bucket["chars"] = len(re.sub(r"\s", "", bucket["text"]))
        sections.append(bucket)
    return sections


def parse(raw_text: str) -> dict:
    """完整解析一份简历文本。"""
    text = raw_text or ""
    sections = split_sections(text)
    found_skills = skill_lib.extract_skills(text)
    by_key = {s["key"]: s for s in sections}

    years = 0
    for match in _YEAR_RE.finditer(text):
        years = max(years, int(match.group(1)))

    plain = re.sub(r"\s", "", text)
    return {
        "sections": sections,
        "skills": found_skills,
        "stats": {
            "chars": len(plain),
            "lines": len([ln for ln in text.splitlines() if ln.strip()]),
            "section_count": len([s for s in sections if s["key"] != _OTHER_KEY]),
            "unclassified_chars": len(re.sub(r"\s", "", by_key.get(_OTHER_KEY, {}).get("text", ""))),
            "years": years,
            "has_phone": bool(_PHONE_RE.search(text)),
            "has_email": bool(_EMAIL_RE.search(text)),
        },
        "missing_sections": [
            title for key, title, _ in SECTION_RULES if key not in by_key and key not in ("basic", "cert")
        ],
    }


# ---------------------------------------------------------------- 缺口对照


def gap(resume_skills: list[str], jobs: list[dict]) -> dict:
    """把一批 JD 的技能要求和你简历里写了的对比。

    jobs 里的每条只用到 title / jd_text / skills / 公司岗位信息。
    JD 里一个词库词都没抽到的，计入 `skipped`，不进分母——否则覆盖率会被
    「一条什么都没写的 JD」稀释。
    """
    have = set(resume_skills or [])
    counts: dict[str, int] = {}
    samples: dict[str, list[dict]] = {}
    used = 0
    skipped = 0

    for job in jobs:
        required = skill_lib.extract_skills(job.get("title"), job.get("skills"), job.get("jd_text"))
        if not required:
            skipped += 1
            continue
        used += 1
        for name in required:
            counts[name] = counts.get(name, 0) + 1
            bucket = samples.setdefault(name, [])
            if len(bucket) < 3:
                bucket.append(
                    {
                        "id": job.get("id"),
                        "title": job.get("title"),
                        "company": job.get("company"),
                        "city": job.get("city"),
                    }
                )

    total = used or 0
    covered = {name: n for name, n in counts.items() if name in have}
    missing = {
        name: n
        for name, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        if name not in have
    }
    # 覆盖率按「被要求的次数」加权，而不是按词个数：一条 JD 提到 Python 一次和
    # 三十三条 JD 提到 Java，市场分量不一样，按词平摊会把覆盖率算得忽高忽低。
    hits_all = sum(counts.values())
    hits_covered = sum(covered.values())

    def rows(source: dict[str, int]) -> list[dict]:
        return [
            {
                "name": name,
                "jobs": n,
                "share": round(n / total, 3) if total else 0,
                "samples": samples.get(name, []),
            }
            for name, n in source.items()
        ]

    return {
        "sample_jobs": used,
        "skipped_jobs": skipped,
        "demanded_skills": len(counts),
        "coverage": round(hits_covered / hits_all, 3) if hits_all else 0,
        "coverage_words": round(len(covered) / len(counts), 3) if counts else 0,
        "covered": rows(covered),
        "missing": rows(missing),
        "resume_skills": list(resume_skills or []),
        "extra": [name for name in (resume_skills or []) if name not in counts],
        "caveat": (
            "覆盖率按「这批 JD 提到某个技能的次数」加权，不是按技能个数平摊——"
            "三十三条 JD 要 Java、一条要 Rust，两者分量不同。"
            "词库只有约 70 个高频词，没被点名的不等于市场不要；「缺」也不等于必须补——"
            "写不上真实经历的词，宁可空着。"
        ),
    }


# ---------------------------------------------------------------- 存储


def _decorate(row) -> dict:
    record = dict(row)
    parsed = parse(record.get("raw_text") or "")
    return {
        "id": record["id"],
        "name": record["name"],
        "is_master": bool(record["is_master"]),
        "created_at": record["created_at"],
        "updated_at": record["updated_at"],
        "skills": parsed["skills"],
        "stats": parsed["stats"],
        "missing_sections": parsed["missing_sections"],
    }


def list_resumes() -> list[dict]:
    conn = connect()
    rows = conn.execute(
        "SELECT id, name, raw_text, is_master, created_at, updated_at FROM resume ORDER BY is_master DESC, updated_at DESC"
    ).fetchall()
    conn.close()
    return [_decorate(row) for row in rows]


def get_resume(resume_id: int) -> dict | None:
    conn = connect()
    row = conn.execute(
        "SELECT id, name, raw_text, is_master, created_at, updated_at FROM resume WHERE id = ?",
        (resume_id,),
    ).fetchone()
    conn.close()
    if not row:
        return None
    record = dict(row)
    parsed = parse(record.get("raw_text") or "")
    return {
        "id": record["id"],
        "name": record["name"],
        "raw_text": record.get("raw_text") or "",
        "is_master": bool(record["is_master"]),
        "created_at": record["created_at"],
        "updated_at": record["updated_at"],
        "sections": parsed["sections"],
        "skills": parsed["skills"],
        "stats": parsed["stats"],
        "missing_sections": parsed["missing_sections"],
    }


def create_resume(name: str, raw_text: str, is_master: bool = False) -> int:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = connect()
    cur = conn.execute(
        "INSERT INTO resume (name, raw_text, is_master, created_at, updated_at) VALUES (?,?,?,?,?)",
        (name.strip(), raw_text or "", 1 if is_master else 0, now, now),
    )
    resume_id = cur.lastrowid
    if is_master:
        conn.execute("UPDATE resume SET is_master = 0 WHERE id <> ?", (resume_id,))
    conn.commit()
    conn.close()
    return resume_id


def update_resume(resume_id: int, name: str | None = None, raw_text: str | None = None,
                  is_master: bool | None = None) -> bool:
    fields, values = [], []
    if name is not None:
        fields.append("name = ?")
        values.append(name.strip())
    if raw_text is not None:
        fields.append("raw_text = ?")
        values.append(raw_text)
    if is_master is not None:
        fields.append("is_master = ?")
        values.append(1 if is_master else 0)
    if not fields:
        return False
    fields.append("updated_at = ?")
    values.append(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    values.append(resume_id)

    conn = connect()
    cur = conn.execute(f"UPDATE resume SET {', '.join(fields)} WHERE id = ?", values)
    changed = cur.rowcount > 0
    if is_master:
        conn.execute("UPDATE resume SET is_master = 0 WHERE id <> ?", (resume_id,))
    conn.commit()
    conn.close()
    return changed


def delete_resume(resume_id: int) -> bool:
    conn = connect()
    cur = conn.execute("DELETE FROM resume WHERE id = ?", (resume_id,))
    conn.commit()
    removed = cur.rowcount > 0
    conn.close()
    return removed