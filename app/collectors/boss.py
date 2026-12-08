"""Boss 直聘适配器。

设计取舍：
  - 只抓列表页，不逐条点详情。列表卡片已含标题/薪资/公司/区域/经验/学历，
    M1 阶段足够，还能把请求量压到最低（详情页最容易被风控）。
  - 所有选择器从 locators/boss.py 取，改版只改那一个文件。
  - 解析不到就落快照并抛错，绝不"成功返回 0 条"——那种静默失败最难查。
"""

import re
import time
from urllib.parse import quote, urljoin

from .base import BaseAdapter, Progress, RawJob, TrackQuery
from .browser import BrowserError
from .locators import boss as L

_JOB_ID_RE = re.compile(r"/job_detail/([^.?#/]+)\.html")


def _js_args() -> dict:
    """把选择器表交给 page.evaluate，改版时仍然只动 locators。"""
    return {
        "jd": L.DETAIL_JD_SELECTORS,
        "intro": L.DETAIL_INTRO_SELECTORS,
        "welfare": L.DETAIL_WELFARE_SELECTOR,
        "skill": L.DETAIL_SKILL_SELECTOR,
        "companyName": L.DETAIL_COMPANY_NAME_SELECTORS,
        "meta": L.DETAIL_COMPANY_META_SELECTOR,
        "address": L.DETAIL_ADDRESS_SELECTORS,
        "companyLink": L.DETAIL_COMPANY_LINK_SELECTOR,
        "companyScopes": L.DETAIL_COMPANY_LINK_SCOPES,
    }


_PICK_COMPANY_LINK_JS = r"""
              const isCompanyPage = (h) => /\/gongsi\/[0-9A-Za-z_~-]+\.html$/.test(h || '');
              const isCompanyJobs = (h) => /\/gongsi\/job\/[0-9A-Za-z_~-]+\.html$/.test(h || '');
              let __VAR__ = '';
              for (const scope of A.companyScopes) {
                for (const a of document.querySelectorAll(scope + ' ' + A.companyLink)) {
                  const h = a.getAttribute('href') || '';
                  if (isCompanyPage(h)) { __VAR__ = h; break; }
                  if (!__VAR__ && isCompanyJobs(h)) { __VAR__ = h; }
                }
                if (__VAR__ && isCompanyPage(__VAR__)) break;
              }
              if (__VAR__ && isCompanyJobs(__VAR__)) { __VAR__ = __VAR__.replace('/gongsi/job/', '/gongsi/'); }
"""


def _pick_company_link_js(varname: str = "companyUrl") -> str:
    """在侧栏范围内找公司主页链接。

    坑：页头导航也有 href="/gongsi/" 的「公司」入口，全局 querySelector 抓到的
    永远是它，跳过去只会落到城市公司索引页。所以这里按范围逐层找，并要求
    href 形如 /gongsi/{id}.html；只找到 /gongsi/job/{id}.html 时也能反推。
    """
    return _PICK_COMPANY_LINK_JS.replace("__VAR__", varname)


class BossAdapter(BaseAdapter):
    name = "boss"
    display_name = "Boss直聘"

    # ---------------- 登录 ----------------

    def _logged_in(self, handle) -> bool:
        try:
            cookies = handle.session.cookies(L.BASE)
            if any(k in cookies for k in L.AUTH_COOKIES):
                return True
        except Exception:  # noqa: BLE001
            pass

        page = handle.session.page
        for sel in L.LOGGED_IN_SELECTORS:
            try:
                if page.query_selector(sel):
                    return True
            except Exception:  # noqa: BLE001
                continue
        return False

    def ensure_login(self, handle, progress: Progress, timeout: int = 300) -> bool:
        progress(3, "检查登录状态…")
        if self._logged_in(handle):
            progress(100, "已登录，无需扫码")
            return True

        page = handle.session.page
        progress(8, "已打开登录页，请在弹出的 Chrome 窗口里扫码")
        page.goto(L.LOGIN_URL, wait_until="domcontentloaded")

        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(2)
            if self._logged_in(handle):
                progress(100, "登录成功")
                return True
            remain = int(deadline - time.time())
            pct = min(95, 8 + int((timeout - remain) / max(timeout, 1) * 87))
            progress(pct, f"等待扫码登录… 剩余 {remain} 秒")

        raise BrowserError(f"登录超时（{timeout} 秒内未检测到登录状态），请重新点击登录")

    # ---------------- 搜索 ----------------

    def search(self, handle, query: TrackQuery, progress: Progress) -> list[RawJob]:
        if not self._logged_in(handle):
            raise BrowserError("尚未登录 Boss 直聘，请先点『登录 Boss』")

        page = handle.session.page
        url = f"{L.SEARCH_URL}?query={quote(query.keyword)}&city={query.city_code}"
        progress(3, f"打开搜索页：{query.keyword} · {query.city}")
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_timeout(2200)

        self._guard_verify(page, "boss-search")

        collected: dict[str, RawJob] = {}
        idle_rounds = 0
        limit = max(1, query.limit)

        for _ in range(40):
            for card in self._cards(page):
                raw = self._parse_card(card, query.city)
                if raw is not None:
                    collected.setdefault(raw.platform_job_id, raw)

            done = len(collected)
            progress(
                min(93, 5 + int(done / limit * 88)),
                f"已抓 {done}/{limit} 条",
            )
            if done >= limit:
                break

            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1400)

            if len(collected) == done:
                idle_rounds += 1
                if idle_rounds >= 3:
                    break
            else:
                idle_rounds = 0

        if not collected:
            snap = handle.session.snapshot("boss-empty")
            raise BrowserError(
                f"没有解析到岗位，可能页面已改版或触发验证。快照已保存：{snap}"
            )

        progress(95, f"共抓到 {len(collected)} 条，开始入库")
        return list(collected.values())[:limit]

    # ---------------- 详情页 ----------------

    def fetch_detail(self, handle, url: str) -> dict:
        """打开一条岗位详情，抠出 JD / 福利 / 公司规模与融资 / 地址。

        只读，不点「立即沟通」，不投递。
        详情页是风控最紧的地方，所以解析不到就抛错 —— 宁可不写库，也不写半条脏数据。
        """
        if not self._logged_in(handle):
            raise BrowserError("尚未登录 Boss 直聘，请先点『登录 Boss』")
        if not url:
            raise BrowserError("这条岗位没有详情页链接")

        page = handle.session.page
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_timeout(1800)
        self._guard_verify(page, "boss-detail")

        data = page.evaluate(
            """
            (A) => {
              const txt = (el) => el ? (el.innerText || '').replace(/\\u00a0/g, ' ').trim() : '';
              const pick = (sels) => {
                for (const s of sels) {
                  const el = document.querySelector(s);
                  if (el && txt(el)) return txt(el);
                }
                return '';
              };
              const uniq = (arr) => Array.from(new Set(arr.filter(Boolean)));
              const jd = pick(A.jd);
              const intro = pick(A.intro);
              const welfare = uniq(Array.from(document.querySelectorAll(A.welfare))
                                     .map((el) => txt(el)).filter((t) => t && t !== '...'));
              const keywords = uniq(Array.from(document.querySelectorAll(A.skill))
                                      .map((el) => txt(el)).filter(Boolean));
              let companyName = '';
              for (const s of A.companyName) {
                const el = document.querySelector(s);
                if (el && el.getAttribute('title')) { companyName = el.getAttribute('title').trim(); break; }
              }
              const meta = uniq(Array.from(document.querySelectorAll(A.meta))
                                  .map((el) => txt(el)).filter(Boolean));
              const address = pick(A.address);
            """
            + _pick_company_link_js()
            + """
              return { jd, intro, welfare, keywords, companyName, meta, address, companyUrl,
                       pageTitle: document.title || '' };
            }
            """,
            _js_args(),
        )

        jd_text = (data.get("jd") or "").strip()
        intro = (data.get("intro") or "").strip()
        if not jd_text and not intro:
            snap = handle.session.snapshot("boss-detail-empty")
            raise BrowserError(
                f"详情页没解析出 JD，可能改版或触发验证。快照：{snap}（页面标题：{data.get('pageTitle') or '空'}）"
            )

        stage = size = industry = ""
        for item in data.get("meta") or []:
            if item in ("公司基本信息",) or item == (data.get("companyName") or ""):
                continue
            if not stage and re.search(r"融资|轮|上市|天使|不需要融资", item):
                stage = item
            elif not size and re.search(r"人|以上|少于|规模", item):
                size = item
            elif not industry:
                industry = item

        link = data.get("companyUrl") or ""
        company_url = urljoin(L.BASE, link) if link else ""

        return {
            "jd_text": jd_text,
            "company_intro": intro,
            "welfare": data.get("welfare") or [],
            "skills": data.get("keywords") or [],
            "company_size": size,
            "company_stage": stage,
            "company_industry": industry,
            "address": data.get("address") or "",
            "company_url": company_url,
        }

    # ---------------- 公司主页 ----------------

    def find_company_link(self, handle, job_url: str) -> str:
        """从岗位详情页侧栏读出公司主页链接。

        岗位详情页是唯一能拿到 company_id 的地方（公司 id 是加密串，推不出来），
        所以老数据补公司信息只能先开一次岗位页。
        """
        if not job_url:
            return ""
        page = handle.session.page
        page.goto(job_url, wait_until="domcontentloaded")
        page.wait_for_timeout(1500)
        self._guard_verify(page, "boss-company-link")
        href = page.evaluate(
            """
            (A) => {
            """
            + _pick_company_link_js()
            + """
              return companyUrl;
            }
            """,
            _js_args(),
        )
        return urljoin(L.BASE, href) if href else ""

    def fetch_company(self, handle, url: str) -> dict:
        """公司主页：简介、规模/融资/行业、工商信息、在招职位数。

        注意：Boss 的公司主页**没有员工评价**，所以这套数据补不了「工作强度」，
        只能补「公司稳定性」和「团队资源」。别指望它解决 WLB。
        """
        page = handle.session.page
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_timeout(2000)
        self._guard_verify(page, "boss-company")

        data = page.evaluate(
            """
            (A) => {
              const txt = (el) => el ? (el.innerText || '').replace(/\\u00a0/g, ' ').trim() : '';
              const pick = (sels) => {
                for (const s of sels) {
                  const el = document.querySelector(s);
                  if (el && txt(el)) return txt(el);
                }
                return '';
              };
              let name = pick(A.name);
              name = name.split('\\n')[0].replace(/收藏$/, '').trim();
              const infoEl = document.querySelector(A.info);
              // 用 textContent 而不是 innerText：分隔符 <em class="dolt">·</em> 在
              // innerText 里会被 CSS 吃掉，三段会粘成「已上市10000人以上互联网」
              const infoRaw = ((infoEl && infoEl.textContent) || '').replace(/\\s+/g, ' ').trim();
              const stats = Array.from(document.querySelectorAll(A.stat))
                                 .map((el) => txt(el).replace(/\\s+/g, ''));
              const business = Array.from(document.querySelectorAll(A.business))
                                    .map((el) => txt(el).replace(/\\s+/g, ' '));
              const intro = txt(document.querySelector(A.intro));
              const address = pick(A.address);
              return { name, infoRaw, stats, business, intro, address,
                       pageTitle: document.title || '' };
            }
            """,
            {
                "name": L.GONGSI_NAME_SELECTORS,
                "info": L.GONGSI_INFO_SELECTOR,
                "intro": L.GONGSI_INTRO_SELECTOR,
                "stat": L.GONGSI_STAT_SELECTOR,
                "business": L.GONGSI_BUSINESS_SELECTOR,
                "address": L.GONGSI_ADDRESS_SELECTORS,
            },
        )

        name = (data.get("name") or "").strip()
        if not name:
            snap = handle.session.snapshot("boss-company-empty")
            raise BrowserError(
                f"公司页没解析出公司名，可能改版。快照：{snap}（标题：{data.get('pageTitle') or '空'}）"
            )

        stage = size = industry = ""
        parts = [p for p in re.split(r"[·\s]+", data.get("infoRaw") or "") if p.strip()]
        for part in parts:
            part = part.strip()
            if not stage and re.search(r"融资|轮|上市|天使", part):
                stage = part
            elif not size and re.search(r"人", part):
                size = part
            elif not industry:
                industry = part

        # 分隔符偶尔被样式吃掉，三段会挤成一串（「已上市10000人以上互联网」），
        # 所以再用模式各自兜一次，行业名靠「减掉已知两段」反推
        raw = data.get("infoRaw") or ""
        m_stage = re.search(r"(已上市|不需要融资|未融资|天使轮|战略融资|[A-D]轮(?:及以上)?)", raw)
        m_size = re.search(r"(\d{1,5}-\d{1,5}人|\d{1,5}人以上|10000人以上|少于\d{1,5}人)", raw)
        stage_token = m_stage.group(1) if m_stage else stage
        size_token = m_size.group(1) if m_size else size
        if not stage and stage_token:
            stage = stage_token
        if not size and size_token:
            size = size_token
        if not industry:
            rest = raw
            for token in (stage_token, size_token):
                if token:
                    rest = rest.replace(token, " ")
            industry = re.sub(r"[·\s]+", " ", rest).strip()[:20]

        # 硬切出来的 stage 可能还粘着人数和行业，剪干净
        for piece in (size_token, industry):
            if piece and piece in stage and stage != piece:
                stage = stage.replace(piece, "").strip(" ·")
        stage = stage[:20]

        # size 同理：分隔符被吃掉时会粘成「1000-9999人汽车研发/制造」
        if size_token and size_token in size and len(size) > len(size_token):
            size = size_token

        biz: dict[str, str] = {}
        for line in data.get("business") or []:
            if "：" in line:
                key, value = line.split("：", 1)
                biz[key.strip()] = value.strip()

        job_count = boss_count = None
        for item in data.get("stats") or []:
            m = re.match(r"(\d+)在招职位", item)
            if m:
                job_count = int(m.group(1))
                continue
            m = re.match(r"(\d+)位BOSS", item)
            if m:
                boss_count = int(m.group(1))

        return {
            "name": name,
            "url": url,
            "size": size,
            "stage": stage,
            "industry": industry,
            "intro": (data.get("intro") or "").strip(),
            "address": (data.get("address") or "").strip(),
            "founded": biz.get("成立时间", ""),
            "capital": biz.get("注册资本", ""),
            "biz_status": biz.get("经营状态", ""),
            "biz_type": biz.get("企业类型", ""),
            "legal_person": biz.get("法定代表人", ""),
            "job_count": job_count,
            "boss_count": boss_count,
        }

    # ---------------- 内部工具 ----------------

    def _cards(self, page):
        for sel in L.CARD_SELECTORS:
            try:
                cards = page.query_selector_all(sel)
                if cards:
                    return cards
            except Exception:  # noqa: BLE001
                continue
        return []

    def _parse_card(self, card, city: str) -> RawJob | None:
        title = self._text(card, L.TITLE)
        if not title:
            return None

        href = self._attr(card, L.LINK, "href")
        job_id = self._job_id(href)
        if not job_id:
            return None

        tags = self._texts(card, L.TAGS)
        area_text = self._text(card, L.AREA)
        city_name, district = self._split_area(area_text)

        exp_req, edu_req = self._split_exp_edu(tags)
        if not exp_req and len(tags) >= 1:
            exp_req = tags[0]
        if not edu_req and len(tags) >= 2:
            edu_req = tags[1]

        return RawJob(
            platform="boss",
            platform_job_id=job_id,
            title=title,
            company=self._text(card, L.COMPANY),
            url=urljoin(L.BASE, href) if href else "",
            salary_text=self._text(card, L.SALARY),
            city=city_name or city,
            district=district,
            exp_req=exp_req,
            edu_req=edu_req,
            tags=tags,
        )

    @staticmethod
    def _job_id(href: str) -> str:
        if not href:
            return ""
        m = _JOB_ID_RE.search(href)
        if m:
            return m.group(1)
        m = re.search(r"[?&]jobId=([^&]+)", href)
        return m.group(1) if m else ""

    @staticmethod
    def _split_area(text: str) -> tuple[str, str]:
        for sep in ("·", "-", " "):
            if sep in text:
                left, right = text.split(sep, 1)
                return left.strip(), right.strip()
        return text.strip(), ""

    @staticmethod
    def _split_exp_edu(tags: list[str]) -> tuple[str, str]:
        exp = edu = ""
        for t in tags:
            if not exp and re.search(r"年|应届|在校|经验", t):
                exp = t
            elif not edu and re.search(r"本科|硕士|博士|大专|高中|中专|学历", t):
                edu = t
        return exp, edu

    def _text(self, el, selectors: list[str]) -> str:
        for sel in selectors:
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
        for sel in selectors:
            try:
                nodes = el.query_selector_all(sel)
                if nodes:
                    values = [(n.inner_text() or "").strip() for n in nodes]
                    return [v for v in values if v]
            except Exception:  # noqa: BLE001
                continue
        return []

    def _attr(self, el, selectors: list[str], name: str) -> str:
        for sel in selectors:
            try:
                node = el.query_selector(sel)
                if node:
                    value = node.get_attribute(name) or ""
                    if value:
                        return value
            except Exception:  # noqa: BLE001
                continue
        return ""

    def _guard_verify(self, page, tag: str) -> None:
        """碰到滑块/验证就立刻停手，不硬刚。"""
        current = (page.url or "").lower()
        if any(k in current for k in L.VERIFY_URL_KEYWORDS):
            raise BrowserError("Boss 要求安全验证，请在浏览器里手动完成后重试")

        for sel in L.VERIFY_SELECTORS:
            try:
                if page.query_selector(sel):
                    raise BrowserError("检测到滑块验证，已停止采集。请手动完成验证后再试")
            except BrowserError:
                raise
            except Exception:  # noqa: BLE001
                continue