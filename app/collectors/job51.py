"""前程无忧 51job 适配器。

搜索页 we.51job.com/pc/search 是 SPA，城市用 `jobArea` 数字码。

卡片上有个很好用的东西：`.joblist-item-job` 的 `sensorsdata` 属性里塞了
埋点 JSON，jobId / jobTitle / jobSalary / jobArea / jobYear / jobDegree / jobTime
全都在里面，比啃 DOM 稳得多，所以优先读它，读不到再退回 DOM 选择器。

风控比 Boss 敏感（同 IP 频繁翻页会跳验证），所以滚动轮次与等待都调小调长。
"""

from __future__ import annotations

import html as html_lib
import json
import re
from urllib.parse import urlencode

from .base import RawJob, TrackQuery
from .listpage import ListPageAdapter
from .locators import job51 as L

SENSORS_CARD = ".joblist-item-job"
SALARY_RE = re.compile(r"\d+(?:\.\d+)?[千kK万]?\s*-\s*\d+(?:\.\d+)?[千kK万](?:·\d{2}薪)?")


class Job51Adapter(ListPageAdapter):
    name = "job51"
    display_name = "前程无忧"
    L = L
    max_rounds = 20
    scroll_wait = 2000
    # 实测：连续开 7 条详情页就弹滑块验证，所以节奏放慢到 9~16 秒一条
    detail_wait = (9.0, 16.0)

    def search_url(self, query: TrackQuery) -> str:
        params = {
            "keyword": query.keyword,
            "jobArea": self._city_code(query.city),
            "searchType": 2,
            "sortType": 0,
            "pageNum": 1,
        }
        return f"{L.SEARCH_URL}?{urlencode(params)}"

    # ---------------- 卡片：优先读埋点 JSON ----------------

    def _parse_card(self, card, city: str) -> RawJob | None:
        node = None
        try:
            node = card.query_selector(SENSORS_CARD)
        except Exception:  # noqa: BLE001
            node = None

        if node is not None:
            raw_attr = node.get_attribute("sensorsdata") or ""
            if raw_attr:
                try:
                    meta = json.loads(html_lib.unescape(raw_attr))
                except ValueError:
                    meta = {}
                if meta.get("jobId") and meta.get("jobTitle"):
                    job_id = str(meta["jobId"])
                    area = (meta.get("jobArea") or "").strip()
                    city_name, district = self._split_area(area)
                    return RawJob(
                        platform=self.name,
                        platform_job_id=job_id,
                        title=html_lib.unescape(meta.get("jobTitle") or "").strip(),
                        company=self._text(card, L.COMPANY),
                        url=f"https://jobs.51job.com/all/{job_id}.html",
                        salary_text=(meta.get("jobSalary") or "").strip(),
                        city=city_name or city,
                        district=district,
                        exp_req=(meta.get("jobYear") or "").strip(),
                        edu_req=(meta.get("jobDegree") or "").strip(),
                        tags=self._texts(card, L.TAGS),
                        publish_text=(meta.get("jobTime") or "").strip(),
                    )

        # 兜底：没有埋点就走 DOM，薪资用正则从卡片文本里捞
        title = self._text(card, L.TITLE)
        href = self._attr(card, L.LINK, "href")
        if not title or not href:
            return None
        job_id = self._job_id(href)
        if not job_id:
            return None

        text = ""
        try:
            text = card.inner_text() or ""
        except Exception:  # noqa: BLE001
            pass
        m = SALARY_RE.search(text.replace(" ", ""))
        tags = [t for t in self._texts(card, L.TAGS) if t]
        city_name, district = self._split_area(self._text(card, L.AREA))

        return RawJob(
            platform=self.name,
            platform_job_id=job_id,
            title=title,
            company=self._text(card, L.COMPANY),
            url=self._absolute(href),
            salary_text=m.group(0) if m else "",
            city=city_name or city,
            district=district,
            exp_req=self._split_exp_edu(tags)[0],
            edu_req=self._split_exp_edu(tags)[1],
            tags=tags,
        )

    def _map_detail(self, data: dict) -> dict:
        return {
            "jd_text": (data.get("jd") or "").strip(),
            "welfare": data.get("welfare") or [],
            "skills": data.get("skills") or [],
            "address": data.get("address") or "",
        }