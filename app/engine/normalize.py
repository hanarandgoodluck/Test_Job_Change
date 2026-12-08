"""原始岗位 → 规范化字段。

全是纯函数，不碰数据库、不碰浏览器，方便单测和批量重算。
"""

import hashlib
import json
import re
import unicodedata
from datetime import datetime

from ..collectors.base import RawJob

# 公司名归一化时反复剥离的后缀（从长到短，避免「有限公司」先被剥掉）
_COMPANY_SUFFIXES = (
    "股份有限公司",
    "有限责任公司",
    "有限公司",
    "（中国）",
    "(中国)",
    "集团",
    "控股",
    "科技",
    "网络",
    "信息",
    "技术",
    "股份",
)

_PUNCT = re.compile(r"[\s\-_·•,，。.、:：;；!！?？'\"“”‘’（）()\[\]【】<>《》/\\|+&]")

# Boss 直聘把薪资里的阿拉伯数字换成了私有区字符（字体反爬），
# 浏览器里看着正常，抓下来的文本是 U+E031..U+E03A，正好依次对应 0..9。
_PUA_BASE = 0xE031
_PUA_LAST = 0xE03A


def decode_font_digits(text: str) -> str:
    """把字体反爬的私有区数字还原成 0-9。幂等，没有 PUA 字符时原样返回。"""
    if not text:
        return text
    if not any(_PUA_BASE <= ord(ch) <= _PUA_LAST for ch in text):
        return text
    return "".join(
        str(ord(ch) - _PUA_BASE) if _PUA_BASE <= ord(ch) <= _PUA_LAST else ch for ch in text
    )


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


_UNIT_FACTOR = {"万": 10000, "w": 10000, "W": 10000, "千": 1000, "k": 1000, "K": 1000}
_SALARY_TOKEN = re.compile(r"(\d+(?:\.\d+)?)\s*([万千kwKW])?")


def parse_salary(text: str) -> tuple[int | None, int | None]:
    """解析薪资区间，返回（月薪下限, 月薪上限）。

    支持：15-25K / 1.5-2万 / 20-30万·年 / 200-300元/天 / 8000-12000
    也支持混用单位：「9千-1.4万」这种（51job 很爱这么写，早先按整串套一个
    单位算，把 9千 当成了 9万，直接把行情分位算歪）。
    日薪与年薪一律折算成月薪（日薪按 21.75 天，年薪按 12 个月）。
    解析不出来返回 (None, None)，绝不猜。
    """
    if not text:
        return None, None

    t = unicodedata.normalize("NFKC", text).replace(" ", "")
    if not t:
        return None, None

    # 时薪不折算：一天干几小时、一个月干几天都是猜的，算出来只会污染行情分位
    if re.search(r"元\s*/\s*(小时|时|h)", t, re.IGNORECASE):
        return None, None

    tokens = [(float(v), u) for v, u in _SALARY_TOKEN.findall(t)]
    if not tokens:
        return None, None

    # 整串的默认单位：只在数字自己没带单位、后面也没带时才用
    if "万" in t:
        default = 10000.0
    elif re.search(r"[kK千]", t):
        default = 1000.0
    else:
        default = 1.0

    def factor(index: int) -> float:
        unit = tokens[index][1]
        if unit:
            return float(_UNIT_FACTOR.get(unit, default))
        # 「3-4千」：后缀只写在最后一个数上，前面的应当继承后面的单位
        for nxt in tokens[index + 1 :]:
            if nxt[1]:
                return float(_UNIT_FACTOR.get(nxt[1], default))
        return default

    low_v = tokens[0][0] * factor(0)
    high_v = tokens[1][0] * factor(1) if len(tokens) > 1 else None

    if "天" in t:
        low_v = low_v * 21.75
        high_v = high_v * 21.75 if high_v is not None else None
    elif "年" in t:
        low_v = low_v / 12
        high_v = high_v / 12 if high_v is not None else None
    elif re.search(r"月薪|/月|元/月", t):
        pass

    # 明显不像月薪的（<500 且没写「元/月」）当作解析失败，别拿去算分位
    if low_v < 500 and "月" not in t:
        return None, None

    return int(round(low_v)), (int(round(high_v)) if high_v is not None else None)


def parse_salary_months(text: str) -> int:
    """从 "·14薪" 里取发薪月数，默认 12。"""
    m = re.search(r"[·・]?\s*(\d{1,2})\s*薪", text or "")
    if m:
        n = int(m.group(1))
        if 12 <= n <= 24:
            return n
    return 12


def company_key(name: str) -> str:
    """公司名归一化：全角转半角、去标点、剥后缀、小写。

    用于跨平台去重与同公司聚合，宁可少合并也不要错合并，所以只剥明确的词尾。
    """
    s = unicodedata.normalize("NFKC", name or "").strip().lower()
    s = _PUNCT.sub("", s)
    changed = True
    while changed and len(s) > 2:
        changed = False
        for suf in _COMPANY_SUFFIXES:
            if s.endswith(suf) and len(s) - len(suf) >= 2:
                s = s[: -len(suf)]
                changed = True
                break
    return s or (name or "").strip().lower()


def _sha1(*parts: str) -> str:
    h = hashlib.sha1()
    for p in parts:
        h.update((p or "").encode("utf-8"))
        h.update(b"\x1f")
    return h.hexdigest()


def split_area(area: str) -> tuple[str, str]:
    """'重庆·渝北区' → ('重庆', '渝北区')"""
    if not area:
        return "", ""
    for sep in ("·", "-", " "):
        if sep in area:
            left, right = area.split(sep, 1)
            return left.strip(), right.strip()
    return area.strip(), ""


def to_job_row(raw: RawJob, source_keyword: str | None = None) -> dict:
    """RawJob → 可直接写库的 dict。"""
    ts = now_text()
    title = decode_font_digits(raw.title)
    company_name = decode_font_digits(raw.company)
    salary_text = decode_font_digits(raw.salary_text)
    exp_req = decode_font_digits(raw.exp_req or "")
    edu_req = decode_font_digits(raw.edu_req or "")

    salary_min, salary_max = parse_salary(salary_text)
    months = parse_salary_months(salary_text)
    city, district = (raw.city, raw.district) if raw.city else split_area("")

    return {
        "platform": raw.platform,
        "platform_job_id": raw.platform_job_id,
        "url": raw.url,
        "title": title.strip(),
        "company": company_name.strip(),
        "company_key": company_key(company_name),
        "salary_min": salary_min,
        "salary_max": salary_max,
        "salary_months": months,
        "salary_text": salary_text,
        "city": city,
        "district": district,
        "exp_req": exp_req.strip(),
        "edu_req": edu_req.strip(),
        "skills": json.dumps(raw.tags, ensure_ascii=False) if raw.tags else None,
        "jd_text": raw.jd_text or None,
        # 智联的搜索结果 JSON 里就带着完整 JD，这种情况插进来就算详情已补，
        # 不必再为它跑一遍详情页（少一次请求就少一分风控）
        "detail_fetched_at": ts if raw.jd_text else None,
        "publish_at": raw.publish_text or None,
        "source_keyword": source_keyword,
        "first_seen_at": ts,
        "last_seen_at": ts,
        "is_active": 1,
        "raw_hash": _sha1(title, company_name, salary_text, exp_req, edu_req),
        "content_hash": _sha1(title, company_name, salary_text, raw.city),
        "created_at": ts,
        "updated_at": ts,
    }