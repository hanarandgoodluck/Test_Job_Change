"""猎聘适配器。

搜索页 liepin.com/zhaopin/ 用 `key` + `dqs`（城市码，见 locators/liepin.py 里从页面
下拉框读出来的真实值）。

坑：猎聘 2026 的卡片类名带构建哈希前缀（`_40108qjbMk` 这种），写死必挂，
只有语义类名（jobCardPcContainer / jobTitleBox / companyName）是稳定的。
薪资那个 span 连语义类名都没有，所以从卡片文本里用正则捞。
"""

from __future__ import annotations

import re
from urllib.parse import urlencode

from .base import RawJob, TrackQuery
from .browser import BrowserError
from .listpage import ListPageAdapter
from .locators import liepin as L

SALARY_RE = re.compile(r"\d+(?:\.\d+)?\s*-\s*\d+(?:\.\d+)?\s*[kK万](?:·\d{1,2}薪)?")
AREA_RE = re.compile(r"【([^】]+)】")
JOB_ID_RE = re.compile(r"/(?:job|a)/(\d{6,})\.shtml")
# 经验/学历那两个 span 的类名同样是哈希的，但文案格式固定，直接按文案认更稳
EXP_RE = re.compile(r"(经验不限|\d+年以下|\d+-\d+年|\d+年以上|在校/应届|应届生|1年以内)")
EDU_KEYWORDS = ("博士", "硕士", "MBA", "本科", "大专", "中专", "高中", "初中", "学历不限")


class LiepinAdapter(ListPageAdapter):
    name = "liepin"
    display_name = "猎聘"
    L = L
    max_rounds = 25
    scroll_wait = 1800
    # 猎聘详情页要登录、且比 51job 更敏感，节奏放到 6~10 秒一条
    detail_wait = (6.0, 10.0)

    def search_url(self, query: TrackQuery) -> str:
        params = {"key": query.keyword, "dqs": self._city_code(query.city), "currentPage": 0}
        return f"{L.SEARCH_URL}?{urlencode(params)}"

    def _parse_card(self, card, city: str) -> RawJob | None:
        href = self._attr(card, L.LINK, "href")
        if not href:
            return None
        m = JOB_ID_RE.search(href)
        if not m:
            return None
        job_id = m.group(1)

        try:
            text = card.inner_text() or ""
        except Exception:  # noqa: BLE001
            text = ""
        flat = re.sub(r"[ \t]+", " ", text)

        title = self._text(card, L.TITLE)
        if not title:
            title = flat.split("\n")[0].strip()
        if not title:
            return None

        salary = ""
        sm = SALARY_RE.search(flat.replace(" ", ""))
        if sm:
            salary = sm.group(0)

        area_text = self._text(card, L.AREA)
        am = AREA_RE.search(area_text) or AREA_RE.search(flat)
        area = am.group(1) if am else area_text
        city_name, district = self._split_area(area.replace("-", "·"))

        tags = [t for t in self._texts(card, L.TAGS) if t]
        exp_req, edu_req = self._split_exp_edu(tags)
        if not exp_req:
            em = EXP_RE.search(flat)
            exp_req = em.group(1) if em else ""
        if not edu_req:
            edu_req = next((k for k in EDU_KEYWORDS if k in flat), "")

        return RawJob(
            platform=self.name,
            platform_job_id=job_id,
            title=title,
            company=self._text(card, L.COMPANY),
            url=f"{L.BASE}/job/{job_id}.shtml",
            salary_text=salary,
            city=city_name or city,
            district=district,
            exp_req=exp_req,
            edu_req=edu_req,
            tags=tags,
        )

    # ---------------- 详情页：要登录，而且两种 URL 形态 ----------------

    # 猎聘的岗位有两种路由：/job/{id}.shtml 和 /a/{id}.shtml。
    # 列表卡片给的多半是 /job/，但**猎头发布的岗位只认 /a/**，用 /job/ 打开就是
    # 「我们找遍了所有地方 此页面似乎不存在」的 404。实测 8 位 id（82xxxxxx 这种
    # 老岗位/猎头岗）几乎全是这个情况，10 位 id 用 /job/ 正常。
    URL_FORMS = (
        re.compile(r"^(?P<base>https?://[^/]+)/job/(?P<id>\d+)\.shtml$"),
        re.compile(r"^(?P<base>https?://[^/]+)/a/(?P<id>\d+)\.shtml$"),
    )

    @classmethod
    def _alternate_url(cls, url: str) -> str:
        for form in cls.URL_FORMS:
            m = form.match(url)
            if m:
                other = "/a/" if "/job/" in form.pattern else "/job/"
                return f"{m.group('base')}{other}{m.group('id')}.shtml"
        return ""

    def fetch_detail(self, handle, url: str) -> dict:
        """猎聘详情页的两个坑，这里一起处理：

        1. 未登录是**登录墙**（302 到 wow.liepin.com 的扫码页），页面上没有 JD。
           先认这个跳转，给一句人话，别让用户以为搜到的岗位都死了。
        2. 猎头岗位只认 `/a/{id}.shtml`，卡片给的是 `/job/{id}.shtml`，打开是 404。
           所以第一种形态失败时换另一种再试一次；两种都不行才算这条岗位真的打不开。
        """
        try:
            return self._fetch_once(handle, url)
        except BrowserError as first:
            if "需要登录" in str(first):
                raise  # 登录墙换 URL 也没用，直接让用户去扫码
            alt = self._alternate_url(url)
            if not alt:
                raise
            try:
                return self._fetch_once(handle, alt)
            except BrowserError:
                raise first from None

    def _fetch_once(self, handle, url: str) -> dict:
        page = handle.session.page
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_timeout(1500)
        current = (page.url or "").lower()
        if "wow.liepin.com" in current or "login" in current:
            raise BrowserError("猎聘详情页需要登录（被跳到登录页），请先点「登录 猎聘」扫码后再补详情")
        return super().fetch_detail(handle, url)

    def _map_detail(self, data: dict) -> dict:
        return {
            "jd_text": (data.get("jd") or "").strip(),
            "welfare": data.get("welfare") or [],
            "skills": data.get("skills") or [],
            "address": data.get("address") or "",
        }