"""列表型平台的通用适配器。

Boss 的适配器是手写的（它有字体反爬、公司主页这些特殊情况）。智联 / 51job / 猎聘
在采集这件事上是同一套动作：

    打开搜索页 → 反复滚动收集卡片 → 解析 → 够数就停

差别全在选择器与 URL 参数上，所以抽成这个基类，三个平台各自只写
`search_url()` 和（需要时）`_map_detail()`。选择器一律放在 locators/*.py。
"""

from __future__ import annotations

import re
import time

from .base import Progress, RawJob, TrackQuery
from .browser import BrowserError


class ListPageAdapter:
    """按 locators 模块驱动的列表页适配器。"""

    name = ""
    display_name = ""
    L = None  # type: ignore[assignment]  # 子类指向自己的 locators 模块
    JOB_ID_RE = re.compile(r"(\d{6,})")
    max_rounds = 30
    scroll_wait = 1600
    # 详情页两条之间的等待区间（秒）。51job 连续开 7 条就弹滑动验证，所以它单独调大
    detail_wait = (3.0, 6.0)

    # ---------------- URL ----------------

    def search_url(self, query: TrackQuery) -> str:
        raise NotImplementedError

    def _city_code(self, city: str) -> str:
        codes = getattr(self.L, "CITY_CODES", {}) or {}
        return codes.get(city) or codes.get("全国") or ""

    # ---------------- 登录 ----------------

    def _logged_in(self, handle) -> bool:
        try:
            cookies = handle.session.cookies(getattr(self.L, "BASE", ""))
            if any(k in cookies for k in getattr(self.L, "AUTH_COOKIES", ())):
                return True
        except Exception:  # noqa: BLE001
            pass

        page = handle.session.page
        for sel in getattr(self.L, "LOGGED_IN_SELECTORS", []):
            try:
                if page.query_selector(sel):
                    return True
            except Exception:  # noqa: BLE001
                continue
        return False

    def ensure_login(self, handle, progress: Progress, timeout: int = 300) -> bool:
        progress(3, f"检查 {self.display_name} 登录状态…")
        if self._logged_in(handle):
            progress(100, "已登录，无需扫码")
            return True

        page = handle.session.page
        page.goto(self.L.LOGIN_URL, wait_until="domcontentloaded")
        progress(8, "已打开登录页，请在弹出的 Chrome 窗口里扫码")
        page.wait_for_timeout(1500)

        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(2)
            if self._logged_in(handle):
                progress(100, "登录成功")
                return True
            remain = int(deadline - time.time())
            pct = min(95, 8 + int((timeout - remain) / max(timeout, 1) * 87))
            progress(pct, f"等待扫码登录… 剩余 {remain} 秒")

        raise BrowserError(f"{self.display_name} 登录超时（{timeout} 秒内未检测到登录态）")

    # ---------------- 搜索 ----------------

    def search(self, handle, query: TrackQuery, progress: Progress) -> list[RawJob]:
        page = handle.session.page
        url = self.search_url(query)
        progress(3, f"打开搜索页：{query.keyword} · {query.city}")
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_timeout(2600)
        self._guard(page, f"{self.name}-search", handle)

        collected: dict[str, RawJob] = {}
        idle = 0
        dropped = 0
        limit = max(1, query.limit)

        for _ in range(self.max_rounds):
            for card in self._cards(page):
                raw = self._parse_card(card, query.city)
                if raw is None:
                    continue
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

            if len(collected) == done:
                idle += 1
                if idle >= 3:
                    break
            else:
                idle = 0

        if not collected:
            snap = handle.session.snapshot(f"{self.name}-empty")
            raise BrowserError(
                f"{self.display_name} 没有解析到岗位：可能未登录、触发验证或页面改版。快照：{snap}"
            )

        progress(95, f"共抓到 {len(collected)} 条" + (f"（跳过 {dropped} 条不相关）" if dropped else "") + "，开始入库")
        return list(collected.values())[:limit]

    def _relevant(self, raw: RawJob, query: TrackQuery) -> bool:
        """过滤平台塞进来的「推荐/猜你喜欢」卡片。

        实测：未登录时智联的 positionList 里会混进完全无关的岗位（搜「软件测试」能
        出来「资深分镜师」），猎聘页尾也有推荐位（搜重庆能混进一个上海的客服）。
        这类噪声会拉低行情分位、污染公司聚合，所以在入库前就丢掉。
        只比对标题与标签，不比对 JD —— JD 里出现关键词太常见，比了等于没比。
        """
        city = (query.city or "").strip()
        if city and city != "全国" and raw.city:
            if city not in raw.city and raw.city not in city:
                return False

        keyword = (query.keyword or "").strip().lower()
        if not keyword:
            return True

        haystack = f"{raw.title} {' '.join(raw.tags or [])}".lower()
        if keyword in haystack:
            return True
        if keyword.isascii():
            return False  # 英文关键词只做整词包含，切窗口没有意义
        # 中文：用 2 字滑窗，容忍「软件测试」对上「测试开发」「软件工程师」这类改写
        windows = {keyword[i : i + 2] for i in range(len(keyword) - 1)}
        return any(w in haystack for w in windows)

    # ---------------- 详情页 ----------------

    def fetch_detail(self, handle, url: str) -> dict:
        if not url:
            raise BrowserError("这条岗位没有详情页链接")

        page = handle.session.page
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_timeout(2000)
        self._guard(page, f"{self.name}-detail", handle)

        data = page.evaluate(self._detail_js(), self._detail_args())

        jd_text = (data.get("jd") or "").strip()
        if not jd_text:
            snap = handle.session.snapshot(f"{self.name}-detail-empty")
            # 这里不能带「验证」两个字：worker 靠关键词区分「单条失败」与「整批风控」，
            # 写上会把「岗位已下线」误判成风控、白白中断整批任务
            raise BrowserError(
                f"详情页没有 JD（岗位可能已下线）：{data.get('pageTitle') or '空标题'}。快照：{snap}"
            )

        return self._map_detail(data)

    def _detail_js(self) -> str:
        return r"""
            (A) => {
              const txt = (el) => el ? (el.innerText || '').replace(/\u00a0/g, ' ').trim() : '';
              const pick = (sels) => {
                for (const s of sels) {
                  const el = document.querySelector(s);
                  if (el && txt(el)) return txt(el);
                }
                return '';
              };
              const uniq = (arr) => Array.from(new Set(arr.filter(Boolean)));
              const jd = pick(A.jd);
              const welfare = uniq(Array.from(document.querySelectorAll(A.welfare)).map(txt).filter(Boolean));
              const skills = uniq(Array.from(document.querySelectorAll(A.skill)).map(txt).filter(Boolean));
              const companyName = pick(A.companyName);
              const address = pick(A.address);
              return { jd, welfare, skills, companyName, address, pageTitle: document.title || '' };
            }
        """

    def _detail_args(self) -> dict:
        L = self.L
        return {
            "jd": getattr(L, "DETAIL_JD_SELECTORS", []),
            "welfare": getattr(L, "DETAIL_WELFARE_SELECTOR", ""),
            "skill": getattr(L, "DETAIL_SKILL_SELECTOR", ""),
            "companyName": getattr(L, "DETAIL_COMPANY_NAME_SELECTORS", []),
            "address": getattr(L, "DETAIL_ADDRESS_SELECTORS", []),
        }

    def _map_detail(self, data: dict) -> dict:
        return {
            "jd_text": (data.get("jd") or "").strip(),
            "welfare": data.get("welfare") or [],
            "skills": data.get("skills") or [],
            "address": data.get("address") or "",
        }

    # ---------------- 卡片解析 ----------------

    def _cards(self, page):
        for sel in self.L.CARD_SELECTORS:
            try:
                cards = page.query_selector_all(sel)
                if cards:
                    return cards
            except Exception:  # noqa: BLE001
                continue
        return []

    def _parse_card(self, card, city: str) -> RawJob | None:
        title = self._text(card, self.L.TITLE) or ""
        href = self._attr(card, self.L.LINK, "href")
        if not title or not href:
            # 有些平台标题在 a 的 title 属性上
            title = title or self._attr(card, self.L.TITLE, "title")
        if not title or not href:
            return None

        job_id = self._job_id(href)
        if not job_id:
            return None

        tags = self._texts(card, self.L.TAGS)
        area_text = self._text(card, self.L.AREA)
        city_name, district = self._split_area(area_text)
        exp_req, edu_req = self._split_exp_edu(tags or [area_text])

        salary = self._text(card, self.L.SALARY)
        salary = re.sub(r"\s+", "", salary or "")

        return RawJob(
            platform=self.name,
            platform_job_id=job_id,
            title=re.sub(r"\s+", " ", title).strip(),
            company=self._text(card, self.L.COMPANY),
            url=self._absolute(href),
            salary_text=salary,
            city=city_name or city,
            district=district,
            exp_req=exp_req,
            edu_req=edu_req,
            tags=[t for t in tags if t],
            publish_text=self._text(card, getattr(self.L, "PUBLISH", [])),
        )

    def _absolute(self, href: str) -> str:
        base = getattr(self.L, "BASE", "")
        if not href:
            return ""
        if href.startswith("http"):
            return href
        if href.startswith("//"):
            return "https:" + href
        return base.rstrip("/") + "/" + href.lstrip("/")

    def _job_id(self, href: str) -> str:
        if not href:
            return ""
        m = re.search(r"jobId=([^&]+)", href) or re.search(r"/([A-Za-z0-9_~-]{6,})\.(?:s?html?)", href)
        if m:
            return m.group(1)
        m = self.JOB_ID_RE.search(href)
        return m.group(1) if m else ""

    # ---------------- 工具 ----------------

    @staticmethod
    def _split_area(text: str) -> tuple[str, str]:
        text = (text or "").strip()
        for sep in ("·", "-", "|", " "):
            if sep in text:
                left, right = text.split(sep, 1)
                return left.strip(), right.strip()
        return text, ""

    @staticmethod
    def _split_exp_edu(tags: list[str]) -> tuple[str, str]:
        exp = edu = ""
        for t in tags or []:
            if not exp and re.search(r"年|应届|在校|经验|实习", t):
                exp = t
            elif not edu and re.search(r"本科|硕士|博士|大专|高中|中专|学历|MBA", t):
                edu = t
        return exp, edu

    def _text(self, el, selectors: list[str]) -> str:
        for sel in selectors or []:
            try:
                node = el.query_selector(sel)
                if node:
                    value = (node.inner_text() or "").strip()
                    if value:
                        return value
            except Exception:  # noqa: BLE001
                continue
        return ""

    def _texts(self, el, selectors: list[str]) -> list[str]:
        for sel in selectors or []:
            try:
                nodes = el.query_selector_all(sel)
                if nodes:
                    values = [(n.inner_text() or "").strip() for n in nodes]
                    values = [v for v in values if v]
                    if values:
                        return values
            except Exception:  # noqa: BLE001
                continue
        return []

    def _attr(self, el, selectors: list[str], name: str) -> str:
        for sel in selectors or []:
            try:
                node = el.query_selector(sel)
                if node:
                    value = node.get_attribute(name) or ""
                    if value:
                        return value
            except Exception:  # noqa: BLE001
                continue
        return ""

    def _guard(self, page, tag: str, handle) -> None:
        """碰到滑块/验证/整页风控提示就立刻停手，不硬刚。"""
        current = (page.url or "").lower()
        for kw in getattr(self.L, "VERIFY_URL_KEYWORDS", ()):
            if kw in current:
                raise BrowserError(f"{self.display_name} 要求安全验证，请在浏览器里手动完成后重试")

        for sel in getattr(self.L, "VERIFY_SELECTORS", []):
            try:
                node = page.query_selector(sel)
            except Exception:  # noqa: BLE001
                continue
            if not node:
                continue
            # 只认「看得见」的验证框：51job 的详情页 DOM 里常年挂着一个隐藏的
            # 验证容器，只看选择器命中会误判成触发风控（实测过一次，白停一整个任务）
            try:
                box = node.bounding_box()
            except Exception:  # noqa: BLE001
                box = None
            if not box or box.get("width", 0) < 4 or box.get("height", 0) < 4:
                continue
            snap = handle.session.snapshot(tag)
            raise BrowserError(f"{self.display_name} 弹出了验证码/滑块（{sel}），已停止采集。快照：{snap}")

        text = ""
        try:
            text = (page.inner_text("body") or "")[:400]
        except Exception:  # noqa: BLE001
            return
        for kw in getattr(self.L, "BLOCK_TEXT_KEYWORDS", ()):
            if kw in text:
                snap = handle.session.snapshot(tag)
                raise BrowserError(f"{self.display_name} 提示「{kw}」，已停止采集。快照：{snap}")

        # 标题也要看：51job 的滑块页标题直接叫「滑动验证页面」，正文首屏反而可能是空的
        try:
            title = page.title() or ""
        except Exception:  # noqa: BLE001
            title = ""
        for kw in ("验证", "安全校验", "人机"):
            if kw in title:
                snap = handle.session.snapshot(tag)
                raise BrowserError(f"{self.display_name} 跳到「{title}」，已停止采集。快照：{snap}")