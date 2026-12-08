"""十个维度的评分规则。

一条贯穿的原则：**没证据就返回 None，不要拿 3 星糊弄自己**。
未知维度会在轴内重归一化，覆盖率低于 0.5 时总分封顶 A 级，
所以"数据不够"会诚实地反映成"分数上不去 + 覆盖率低"，而不是假高分。

M2 只有列表页数据（标题/公司/薪资/城市/经验/学历/标签）。
M2.5 抓了详情页之后，JD、福利、公司规模/融资/行业、详细地址到手，
WLB、团队资源、公司稳定性、行业前景这四维才有据可依——
但每一条都只是"一段文字推出来的"，所以证据里必须写清是哪句话推的。
"""

import json
import re

AXIS_A = ("skill", "growth", "salary", "location", "wlb")
AXIS_B = ("core", "stability", "freshness", "resource", "industry")

LABELS = {
    "skill": "岗位技能",
    "growth": "履历成长",
    "salary": "薪资区间",
    "location": "办公地点",
    "wlb": "工作强度",
    "core": "岗位核心度",
    "stability": "公司稳定性",
    "freshness": "岗位新鲜度",
    "resource": "团队资源",
    "industry": "行业前景",
}

# 轴内默认等权，可在 job_track.weights 里覆盖，例如 {"salary": 1.6, "wlb": 0.8}
DEFAULT_WEIGHTS = {dim: 1.0 for dim in AXIS_A + AXIS_B}

# 岗位级别词：用来推「履历成长」
_LEVEL_HIGH = ("架构", "负责人", "leader", "主管", "经理", "专家", "资深", "高级", "技术负责人")
_LEVEL_LOW = ("初级", "助理", "实习", "应届", "培训生")

# 外包/劳务特征：命中直接判 D，不参与打分
_OUTSOURCE = ("外包", "人力", "劳务", "派遣", "驻场", "外派", "bpo")

# 行业信号词 → 行业前景给分
_INDUSTRY_HOT = (
    "ai", "人工智能", "大模型", "算法", "智驾", "自动驾驶", "机器人", "半导体", "芯片",
    "新能源", "储能", "医疗", "生物", "量化", "金融科技", "跨境电商", "saas", "云计算",
)
_INDUSTRY_PLAIN = ("传统", "代理", "代运营", "中介", "中介服务", "批发", "餐饮", "贸易")

# JD 里的工作强度信号。只认明确的作息表述，福利（五险一金）不算强度证据。
_WLB_NEG = ("996", "大小周", "单休", "周六上班", "六天工作", "轮班", "倒班", "经常加班", "加班较多", "狼性")
_WLB_POS = ("双休", "周末双休", "弹性工作", "弹性上下班", "做五休二", "五天工作制", "朝九晚五", "不加班")
# 福利里的加班补偿：不是"要加班"的直接证据，只是弱信号，所以单独给分
_WLB_OT_WELFARE = ("加班补助", "夜班补助", "加班费", "三薪", "值班补贴")

# JD 里的岗位核心度信号
_CORE_STRONG = ("核心模块", "核心业务", "主导", "从0到1", "从 0 到 1", "架构设计", "技术方案", "独立负责")
_CORE_WEAK = ("驻场", "外派", "外包项目", "答疑", "数据标注", "文档整理", "日常巡检", "值班")

# 标题里的非研发岗：这类岗位会命中方向词（"python 课程销售"），但方向其实跑偏了
_CORE_OFFTRACK = ("销售", "客服", "顾问", "讲师", "课程", "电销", "招商", "拓展", "运营", "市场", "助理")
_CORE_ONTECH = ("开发", "工程师", "研发", "架构", "算法", "技术", "后端", "前端", "数据")

# 公司规模 → 团队资源（人数只是代理指标，看不到真实团队构成）
_SIZE_STARS = (
    ("10000", 4.6),
    ("1000", 4.2),
    ("500", 3.8),
    ("100", 3.4),
    ("20", 2.8),
)

# 融资阶段 → 公司稳定性
_STAGE_STARS = (
    ("已上市", 4.6),
    ("D轮", 4.2),
    ("C轮", 4.0),
    ("战略融资", 3.8),
    ("B轮", 3.7),
    ("A轮", 3.4),
    ("天使", 3.0),
    ("未融资", 2.8),
    ("不需要融资", 3.9),
)


def _clamp(value: float, low: float = 1.0, high: float = 5.0) -> float:
    return max(low, min(high, value))


def _jd(job: dict) -> str:
    return job.get("jd_text") or ""


def _welfare(job: dict) -> list[str]:
    raw = job.get("welfare")
    if not raw:
        return []
    try:
        value = json.loads(raw)
        return [str(v).strip() for v in value if str(v).strip()]
    except (ValueError, TypeError):
        return []


def _founded_year(job: dict) -> int | None:
    """从公司介绍里找成立年份，用来判断是老公司还是刚起步。"""
    text = f"{job.get('company_intro') or ''} {job.get('company') or ''}"
    m = re.search(r"(?:成立于|创立于|创建于)\s*(\d{4})", text)
    return int(m.group(1)) if m else None


def _year_of(text: str) -> int | None:
    m = re.search(r"(\d{4})", text or "")
    return int(m.group(1)) if m else None


def _capital_wan(text: str) -> float | None:
    """注册资本换算成万元，用来做量级判断（500万 / 1.2亿）。"""
    if not text:
        return None
    m = re.search(r"([\d.]+)\s*(亿|万)", text)
    if not m:
        return None
    value = float(m.group(1))
    return value * 10000 if m.group(2) == "亿" else value


def detect_redlines(job: dict, track: dict) -> list[str]:
    """红线一票否决。只判能判的，判不了的老实说判不了。"""
    hits: list[str] = []
    text = f"{job.get('title') or ''} {job.get('company') or ''}".lower()

    if any(word in text for word in _OUTSOURCE):
        hits.append("外包/人力/驻场")

    floor = track.get("salary_floor")
    salary_min = job.get("salary_min")
    if floor and salary_min and salary_min < floor:
        hits.append(f"低于期望底薪（{salary_min} < {floor}）")

    return hits


def _dim_skill(job: dict, ctx: dict) -> tuple[float | None, str]:
    skills = ctx["skills"]
    if not skills:
        return None, "标题、标签、JD 里都没有可识别的技术栈"

    count = len(skills)
    stars = 3.0 if count == 1 else 3.5 if count == 2 else 4.0 if count <= 4 else 4.5

    jd = _jd(job)
    keyword = (ctx["track"].get("keyword") or "").strip().lower()
    tokens = [t for t in re.split(r"[\s/、,，+]+", keyword) if t]
    list_hit = [s for s in skills if any(t in s.lower() for t in tokens)]
    jd_hit = [t for t in tokens if t and t in jd.lower()]

    if jd:
        if list_hit or jd_hit:
            stars = _clamp(stars + 0.3)
            tail = "，JD 正文也对得上"
        else:
            stars = _clamp(min(stars, 3.6))
            tail = "，但 JD 正文没出现方向关键词"
    else:
        tail = "（仅列表卡片，JD 未抓）"

    return stars, f"识别到 {count} 项技能：{'、'.join(skills[:5])}{tail}"


def _dim_growth(job: dict, ctx: dict) -> tuple[float | None, str]:
    title = (job.get("title") or "").lower()
    if any(w in title for w in _LEVEL_LOW):
        return 2.4, "标题含初级/实习类字样"
    if any(w in title for w in _LEVEL_HIGH):
        return 4.4, "标题含高级/负责人字样，成长空间较好"

    exp = job.get("exp_req") or ""
    years = re.search(r"(\d+)\s*-\s*(\d+)\s*年", exp)
    if years:
        top = int(years.group(2))
        if top >= 10:
            return 4.2, f"要求 {exp}，岗位天花板较高"
        if top >= 5:
            return 3.8, f"要求 {exp}，中高级岗位"
        return 3.2, f"要求 {exp}，常规区间"
    if "不限" in exp:
        return 2.8, "经验不限，通常偏基础岗"
    return None, "标题与经验要求都没给出级别信号"


def _dim_salary(job: dict, ctx: dict) -> tuple[float | None, str]:
    low, high = job.get("salary_min"), job.get("salary_max")
    if not low and not high:
        return None, "薪资未公开（面议或日薪）"
    low = low or high
    high = high or low
    months = job.get("salary_months") or 12
    mid = (low + high) / 2 * months / 12

    p50 = ctx.get("market_p50")
    if p50:
        ratio = mid / p50
        stars = _clamp(1.6 + (ratio - 0.75) * 4.2)
        return stars, f"月均 {int(mid)}，同城同关键词中位 {int(p50)}（比值 {ratio:.2f}）"

    floor = ctx["track"].get("salary_floor")
    if floor:
        ratio = mid / floor
        stars = _clamp(1.4 + (ratio - 0.85) * 3.6)
        return stars, f"月均 {int(mid)}，期望底薪 {floor}（比值 {ratio:.2f}）"

    # 没有底薪也没有行情样本时，只按绝对水平粗判，明说是粗判
    if mid >= 25000:
        return 4.2, f"月均 {int(mid)}，绝对水平较高（未设底薪，属粗判）"
    if mid >= 15000:
        return 3.6, f"月均 {int(mid)}，绝对水平中等偏上（未设底薪，属粗判）"
    if mid >= 9000:
        return 3.0, f"月均 {int(mid)}，绝对水平中等（未设底薪，属粗判）"
    return 2.4, f"月均 {int(mid)}，绝对水平偏低（未设底薪，属粗判）"


def _dim_location(job: dict, ctx: dict) -> tuple[float | None, str]:
    track_city = (ctx["track"].get("city") or "").strip()
    job_city = (job.get("city") or "").strip()
    if not track_city:
        return None, "求职方向没设城市，无法判断"
    if not job_city:
        return None, "岗位没解析出城市"

    address = job.get("address") or ""
    where = address or f"{job_city}·{job.get('district') or '区县未知'}"
    if job_city == track_city:
        return 4.2, f"同城（{where}），通勤距离仍未评估"
    return 1.6, f"岗位在 {job_city}，与目标城市 {track_city} 不符"


def offtrack_reason(job: dict, track: dict) -> str:
    """标题是销售/运营类，却因为带方向词被搜出来 —— 这类岗不算"你要的岗"。

    单独抽出来是因为它不只影响「岗位核心度」一维：
    一个"python 课程销售"薪资可以很高、公司也是 C 轮大厂，十维里好几维都好看，
    但它根本不是研发岗。所以评分阶段要拿它单独做封顶，而不是让它混进推荐区。
    """
    keyword = (track.get("keyword") or "").strip().lower()
    if not keyword:
        return ""
    title = (job.get("title") or "").lower()
    off = [w for w in _CORE_OFFTRACK if w in title]
    on = [w for w in _CORE_ONTECH if w in title]
    if off and not on:
        return f"标题含「{off[0]}」，不是研发岗"
    return ""


def _dim_core(job: dict, ctx: dict) -> tuple[float | None, str]:
    keyword = (ctx["track"].get("keyword") or "").strip().lower()
    title = (job.get("title") or "").lower()
    if not keyword:
        return None, "求职方向没设关键词"

    tokens = [t for t in re.split(r"[\s/、,，+]+", keyword) if t]
    hit = sum(1 for t in tokens if t in title)
    offtrack = [w for w in _CORE_OFFTRACK if w in title]
    ontech = [w for w in _CORE_ONTECH if w in title]

    jd = _jd(job)
    if offtrack and not ontech:
        # "python 课程销售" 会命中方向词，但这不是研发岗，必须按跑题处理
        base, note = 1.8, f"标题是「{offtrack[0]}」类岗位，只有方向词相同，不是研发岗"
    elif hit == 0 and keyword not in title:
        jd_hit = bool(jd) and any(t and t in jd.lower() for t in tokens)
        if jd_hit:
            base, note = 3.4, f"标题没写「{keyword}」，但 JD 里明确要求，方向仍对得上"
        else:
            base, note = 2.0, f"标题不含方向关键词「{keyword}」，可能跑题"
    else:
        base = 4.4 if hit >= len(tokens) else 3.6
        note = f"标题命中方向关键词「{keyword}」"

    if not (offtrack and not ontech) and any(w in title for w in ("负责人", "组长", "主管", "经理", "架构")):
        base = _clamp(base + 0.5)
    if re.search(r"兼职|实习|外包|助理", title):
        base = _clamp(base - 1.0)

    if jd:
        strong = [w for w in _CORE_STRONG if w in jd]
        weak = [w for w in _CORE_WEAK if w in jd]
        if strong:
            base = _clamp(base + 0.4)
            note += f"，JD 出现「{strong[0]}」"
        elif weak:
            base = _clamp(base - 0.4)
            note += f"，JD 出现「{weak[0]}」"
    return base, note


def _dim_stability(job: dict, ctx: dict) -> tuple[float | None, str]:
    comp = job.get("_company") or {}
    stage = (job.get("company_stage") or comp.get("stage") or "").strip()
    size = (job.get("company_size") or comp.get("size") or "").strip()
    status = (comp.get("biz_status") or "").strip()
    capital = (comp.get("capital") or "").strip()
    year = _year_of(comp.get("founded") or "") or _founded_year(job)

    # 工商信息是硬证据：注销/吊销的公司，融资再漂亮也不能去
    if status and any(w in status for w in ("注销", "吊销", "清算", "停业")):
        return 1.2, f"工商经营状态为「{status}」，这家公司主体已经不正常了"

    stars = None
    parts: list[str] = []
    if stage:
        for key, val in _STAGE_STARS:
            if key in stage:
                stars = val
                parts.append(stage)
                break

    if size:
        m = re.search(r"(\d+)", size.replace(",", ""))
        if m:
            people = int(m.group(1))
            if stars is not None:
                if people >= 1000:
                    stars = _clamp(stars + 0.3)
                elif people < 20:
                    stars = _clamp(stars - 0.4)
            parts.append(size)

    if year:
        age = datetime_now_year() - year
        parts.append(f"{year} 年成立（约 {age} 年）")
        if stars is not None:
            if age >= 10:
                stars = _clamp(stars + 0.2)
            elif age <= 2:
                stars = _clamp(stars - 0.5)

    capital_wan = _capital_wan(capital)
    if capital_wan is not None:
        parts.append(f"注册资本 {capital}")
        if stars is not None:
            if capital_wan >= 1000:
                stars = _clamp(stars + 0.3)
            elif capital_wan < 100:
                stars = _clamp(stars - 0.3)

    if status:
        parts.append(status)

    if stars is None:
        # 代招/匿名公司页没有侧栏，但公司名里常常直接写着「已上市」「集团」
        company = job.get("company") or ""
        if "上市公司" in company or "已上市" in company:
            return 3.8, f"公司名写作「{company}」，上市只是名字里的说法（弱信号）"
        if "集团" in company:
            return 3.4, f"公司名含「集团」（弱信号，没拿到融资与规模）"
        return None, "详情页没给出融资阶段与规模，不臆测"

    return stars, " · ".join(parts) + "（融资阶段与经营年限只是稳定性代理指标）"


def datetime_now_year() -> int:
    from datetime import datetime

    return datetime.now().year


def _dim_freshness(job: dict, ctx: dict) -> tuple[float | None, str]:
    days = ctx.get("days_old")
    if days is None:
        return None, "缺少抓取时间"
    note = "列表页没有发布时间，用首次抓取时间代替"
    if days <= 3:
        return 4.5, f"3 天内抓到（{note}）"
    if days <= 7:
        return 4.0, f"一周内抓到（{note}）"
    if days <= 14:
        return 3.2, f"两周内抓到（{note}）"
    return 2.4, f"超过两周没再见到（{note}）"


def _dim_resource(job: dict, ctx: dict) -> tuple[float | None, str]:
    comp = job.get("_company") or {}
    size = (job.get("company_size") or comp.get("size") or "").strip()
    job_count = comp.get("job_count")
    tail = ""
    if job_count:
        tail = f"，公司主页显示在招 {job_count} 个职位"

    if not size:
        return None, "详情页没有公司规模，团队构成看不到" + tail

    stars = None
    digits = re.sub(r"[^\d]", "", size)
    people = int(digits) if digits else 0
    for key, val in _SIZE_STARS:
        if key in size or people >= int(key):
            stars = val
            break
    if stars is None:
        stars = 2.4
    return stars, f"公司规模 {size}{tail}（人数只是团队资源的代理指标，具体部门看不到）"


def _dim_wlb(job: dict, ctx: dict) -> tuple[float | None, str]:
    jd = _jd(job)
    welfare = _welfare(job)
    if not jd and not welfare:
        return None, "还没抓详情页，没有 JD 与福利可看"

    text = f"{jd} {' '.join(welfare)}"
    neg = [w for w in _WLB_NEG if w in text]
    pos = [w for w in _WLB_POS if w in text]

    if pos and not neg:
        stars = _clamp(3.9 + 0.25 * min(2, len(pos)))
        return stars, f"JD/福利提到「{'、'.join(pos[:3])}」"
    if neg and not pos:
        stars = _clamp(3.0 - 0.5 * len(neg), 1.2)
        return stars, f"JD/福利出现「{'、'.join(neg[:3])}」，强度偏大"
    if pos and neg:
        return 3.0, f"既有「{pos[0]}」也有「{neg[0]}」，两说，按中性给分"

    ot = [w for w in _WLB_OT_WELFARE if w in ' '.join(welfare)]
    if ot:
        return 2.8, f"福利里单独给了「{'、'.join(ot[:2])}」，说明加班是常态（弱信号，不是明写要加班）"

    return None, "JD 没写双休/大小周/加班，福利也不含作息线索，不猜"


def _dim_industry(job: dict, ctx: dict) -> tuple[float | None, str]:
    industry = (job.get("company_industry") or "").strip()
    title = (job.get("title") or "").lower()

    if industry:
        low = industry.lower()
        hot = [w for w in _INDUSTRY_HOT if w in low]
        plain = [w for w in _INDUSTRY_PLAIN if w in low]
        if hot:
            return 4.2, f"公司行业「{industry}」命中景气词「{hot[0]}」"
        if plain:
            return 2.4, f"公司行业「{industry}」偏传统/中介类"
        return 3.2, f"公司行业「{industry}」，中性给分（未命中景气或衰退词）"

    text = f"{title} {job.get('company') or ''}".lower()
    if any(w in text for w in _INDUSTRY_HOT):
        hit = next(w for w in _INDUSTRY_HOT if w in text)
        return 3.8, f"出现行业信号词「{hit}」"
    if any(w in text for w in _INDUSTRY_PLAIN):
        return 2.2, "行业偏传统/中介类"
    return None, "没有行业信息（公司简介未抓取）"


_RULES = {
    "skill": _dim_skill,
    "growth": _dim_growth,
    "salary": _dim_salary,
    "location": _dim_location,
    "wlb": _dim_wlb,
    "core": _dim_core,
    "stability": _dim_stability,
    "freshness": _dim_freshness,
    "resource": _dim_resource,
    "industry": _dim_industry,
}


def evaluate(job: dict, ctx: dict) -> dict[str, dict]:
    """对单条岗位跑完十维，返回 {dim: {label, axis, stars, known, evidence}}。"""
    dims: dict[str, dict] = {}
    for dim, rule in _RULES.items():
        stars, evidence = rule(job, ctx)
        # 0 星按设计不进分子分母，等价于"这维无效"
        if stars is not None and stars <= 0:
            stars = None
        dims[dim] = {
            "label": LABELS[dim],
            "axis": "A" if dim in AXIS_A else "B",
            "stars": None if stars is None else round(float(stars), 2),
            "known": stars is not None,
            "evidence": evidence,
        }
    return dims