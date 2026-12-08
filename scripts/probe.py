r"""Boss 页面探活：真开一次浏览器，看看当前页面结构和选择器对不对得上。

用途只有一个：**改版排查**。它会开一个真 Chrome 窗口，请先关掉正在跑的采集。

    .\.venv\Scripts\python.exe scripts\probe.py
    .\.venv\Scripts\python.exe scripts\probe.py python 重庆

它不写数据库、不点岗位详情，只读列表页，并把 DOM 快照存到 data/logs/。
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import config  # noqa: E402
from app.collectors.browser import BrowserSession  # noqa: E402
from app.collectors.locators import boss as L  # noqa: E402
from urllib.parse import quote  # noqa: E402


def main() -> None:
    keyword = sys.argv[1] if len(sys.argv) > 1 else "python"
    city = sys.argv[2] if len(sys.argv) > 2 else "重庆"
    city_code = L.CITY_CODES.get(city, L.CITY_CODES["全国"])

    session = BrowserSession(config.BROWSER_DIR)
    try:
        print("启动 Chrome …")
        session.ensure_started()
        page = session.page

        cookies = session.cookies(L.BASE)
        logged = [name for name in L.AUTH_COOKIES if name in cookies]
        print(f"\n[1] 登录态 cookie：{logged or '无'}")

        url = f"{L.SEARCH_URL}?query={quote(keyword)}&city={city_code}"
        print(f"[2] 打开：{url}")
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_timeout(3000)
        print(f"    实际停在：{page.url}")

        if any(k in (page.url or "").lower() for k in L.VERIFY_URL_KEYWORDS):
            print("    ⚠ 被重定向到验证页")

        print("\n[3] 卡片选择器命中数")
        best = None
        for sel in L.CARD_SELECTORS:
            try:
                n = len(page.query_selector_all(sel))
            except Exception as exc:  # noqa: BLE001
                print(f"    {sel:<26} 报错 {exc}")
                continue
            print(f"    {sel:<26} {n}")
            if n and best is None:
                best = (sel, page.query_selector_all(sel))

        if not best:
            path = session.snapshot("probe-no-card")
            print("\n  ✗ 一张卡片都没命中。页面大概率改版或未登录。")
            print(f"    快照：{path}")
            print("    下一步：打开快照找真实 class，改 app/collectors/locators/boss.py")
            return

        sel, cards = best
        print(f"\n[4] 用 {sel} 解析前 3 张卡片")

        def first_text(el, selectors):
            for s in selectors:
                try:
                    node = el.query_selector(s)
                    if node:
                        v = (node.inner_text() or "").strip()
                        if v:
                            return v
                except Exception:  # noqa: BLE001
                    pass
            return ""

        for idx, card in enumerate(cards[:3], 1):
            title = first_text(card, L.TITLE)
            salary = first_text(card, L.SALARY)
            company = first_text(card, L.COMPANY)
            area = first_text(card, L.AREA)
            href = ""
            for s in L.LINK:
                try:
                    node = card.query_selector(s)
                    if node and node.get_attribute("href"):
                        href = node.get_attribute("href")
                        break
                except Exception:  # noqa: BLE001
                    pass
            print(f"    #{idx}")
            print(f"      标题 {title or '✗ 未命中'}")
            print(f"      薪资 {salary or '✗ 未命中'}")
            print(f"      公司 {company or '✗ 未命中'}")
            print(f"      区域 {area or '✗ 未命中'}")
            print(f"      链接 {href or '✗ 未命中'}")

        path = session.snapshot("probe-ok")
        print(f"\n[5] 快照：{path}")
        print("    若上面有 ✗，就改 locators/boss.py 里对应的候选列表。")

    finally:
        session.close()
        print("\n浏览器已关闭")


if __name__ == "__main__":
    main()