"""智联招聘适配器。

跟 Boss 最大的不同：智联的搜索结果页会把**整页岗位数据（含完整 JD）**
塞进 `<script>__INITIAL_STATE__={...}</script>`，所以不用逐条开详情页，
一次列表就拿到标题、薪资、公司、规模、行业、技能、福利、JD、地址。

这既快又省风控额度：Boss 补 20 条详情要开 20 次页面，智联 0 次。

代价是依赖页面里的 JSON 结构（`positionList[i]`），所以解析写成「先找数组、
再取字段、取不到就退化成 DOM 卡片」，两套都留着。
"""

from __future__ import annotations

import json
import re
from urllib.parse import urlencode

from .base import Progress, RawJob, TrackQuery
from .browser import BrowserError
from .listpage import ListPageAdapter
from .locators import zhaopin as L


def extract_initial_state(html: str) -> dict | None:
    """从 HTML 里抠 `__INITIAL_STATE__={...}`。

    它是一个裸赋值（没有 var/window.），在页面里是全局变量，但 SPA 导航后
    直接读 window 可能拿不到，所以从源码做括号配平最稳。
    """
    key = "__INITIAL_STATE__="
    i = html.find(key)
    if i < 0:
        return None
    i += len(key)
    depth = 0
    in_str = False
    esc = False
    for j in range(i, len(html)):
        ch = html[j]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(html[i : j + 1])
                except ValueError:
                    return None
    return None


def _labels(items) -> list[str]:
    """skillLabel / welfareLabel 都是 [{value: 'Python'}] 这种。"""
    out: list[str] = []
    for item in items or []:
        if isinstance(item, dict):
            text = item.get("value") or item.get("name") or item.get("label") or ""
        else:
            text = str(item)
        text = str(text).strip()
        if text and text not in out:
            out.append(text)
    return out


class ZhaopinAdapter(ListPageAdapter):
    name = "zhaopin"
    display_name = "智联招聘"
    L = L
    max_rounds = 8       # 每滚一屏就有 20 条，滚动次数比 Boss 少得多
    scroll_wait = 1800

    def search_url(self, query: TrackQuery) -> str:
        params = {"kw": query.keyword, "jl": self._city_code(query.city), "p": 1}
        return f"{L.SEARCH_URL}?{urlencode(params)}"

    # ---------------- 搜索：优先吃首屏 JSON ----------------

    def search(self, handle, query: TrackQuery, progress: Progress) -> list[RawJob]:
        page = handle.session.page
        progress(3, f"打开搜索页：{query.keyword} · {query.city}")
        page.goto(self.search_url(query), wait_until="domcontentloaded")
        page.wait_for_timeout(2600)
        self._guard(page, "zhaopin-search", handle)

        limit = max(1, query.limit)
        collected: dict[str, RawJob] = {}
        dropped = 0

        for round_no in range(self.max_rounds):
            html = page.content()
            state = extract_initial_state(html)
            if state:
                for raw in self._from_state(state, query.city):
                    if not self._relevant(raw, query):
                        dropped += 1
                        continue
                    collected.setdefault(raw.platform_job_id, raw)

            done = len(collected)
            tail = f"，跳过 {dropped} 条不相关" if dropped else ""
            progress(min(93, 5 + int(done / limit * 88)), f"已抓 {done}/{limit} 条{tail}")
            if done >= limit:
                break

            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(self.scroll_wait)
            if not state and round_no >= 1:
                break

        if not collected:
            # JSON 结构变了就退化成 DOM 卡片，至少别整批失败
            for card in self._cards(page):
                raw = self._parse_card(card, query.city)
                if raw is not None and self._relevant(raw, query):
                    collected.setdefault(raw.platform_job_id, raw)

        if not collected:
            snap = handle.session.snapshot("zhaopin-empty")
            raise BrowserError(
                f"智联没有解析到岗位：可能触发验证或页面改版（首屏 JSON 与 DOM 都没命中）。快照：{snap}"
            )

        progress(95, f"共抓到 {len(collected)} 条，开始入库")
        return list(collected.values())[:limit]

    def _from_state(self, state: dict, city: str) -> list[RawJob]:
        items = state.get("positionList") or []
        out: list[RawJob] = []
        for it in items:
            if not isinstance(it, dict):
                continue
            title = it.get("name") or (it.get("jobDetailData", {}).get("position", {}).get("base", {}) or {}).get("positionName") or ""
            url = it.get("positionURL") or it.get("positionUrl") or ""
            job_id = str(it.get("jobId") or "")
            if not title or not job_id:
                continue
            if not url:
                url = f"{L.BASE}/jobdetail/{it.get('number') or job_id}.htm"

            pos = ((it.get("jobDetailData") or {}).get("position") or {})
            desc = pos.get("desc") or {}
            work = pos.get("workLocation") or {}

            district = it.get("cityDistrict") or ""
            work_city = it.get("workCity") or ""
            if not work_city:
                addr = (work.get("address") or "").replace("工作地点：", "")
                work_city = addr.split("·")[0].strip() or city

            # 薪资：salary60 是展示文案（1.5-2.5万），salaryReal 是裸数字（15001-25000）
            salary_text = it.get("salary60") or ""
            if not salary_text:
                real = it.get("salaryReal") or ""
                if real:
                    nums = re.findall(r"\d+", real)
                    if len(nums) >= 2:
                        salary_text = f"{round(int(nums[0]) / 1000)}-{round(int(nums[1]) / 1000)}K"

            skills = _labels(it.get("skillLabel")) or [t.get("name", "") for t in (it.get("jobSkillTags") or []) if isinstance(t, dict)]
            welfare = _labels(it.get("welfareLabel")) or _labels(desc.get("welfareLabel")) or _labels(desc.get("welfareTags"))

            out.append(
                RawJob(
                    platform=self.name,
                    platform_job_id=job_id,
                    title=str(title).strip(),
                    company=(it.get("companyName") or "").strip(),
                    url=url,
                    salary_text=salary_text,
                    city=work_city.strip(),
                    district=district.strip(),
                    exp_req=(it.get("workingExp") or "").strip(),
                    edu_req=(it.get("education") or "").strip(),
                    tags=[s for s in skills if s],
                    jd_text=(desc.get("description") or "").strip(),
                    publish_text=(it.get("publishTime") or "").strip(),
                )
            )
        return out

    # ---------------- 详情页：仅作兜底 ----------------

    def _map_detail(self, data: dict) -> dict:
        return {
            "jd_text": (data.get("jd") or "").strip(),
            "welfare": data.get("welfare") or [],
            "skills": data.get("skills") or [],
            "address": data.get("address") or "",
        }