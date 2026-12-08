"""探活：用真浏览器打开某个平台的搜索页，报告「每个选择器候选择中几个」。

改版排查和新增平台时的第一步。它会开真 Chrome（用 data/browser 的登录态），
所以**必须先停掉 7788 服务**，否则两个进程抢同一个 profile。

    python scripts/probe_platform.py zhaopin --keyword python --city 重庆
    python scripts/probe_platform.py job51 --keyword 测试开发
    python scripts/probe_platform.py liepin --keyword python --category

结尾会打印登录态、卡片数、前两条卡片的抓取结果，并把 DOM 落到
data/logs/probe-{platform}.html。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config  # noqa: E402
from app.collectors.base import TrackQuery  # noqa: E402
from app.collectors.browser import SessionHandle  # noqa: E402
from app.collectors.registry import get_adapter  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("platform")
    ap.add_argument("--keyword", default="python")
    ap.add_argument("--city", default="重庆")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--category", action="store_true", help="顺便打印卡片 DOM 片段，判断结构")
    ap.add_argument("--keep", action="store_true", help="跑完不关浏览器，方便人工扫码/排查")
    args = ap.parse_args()

    adapter = get_adapter(args.platform)
    handle = SessionHandle(config.BROWSER_DIR)

    try:
        query = TrackQuery(keyword=args.keyword, city=args.city, limit=args.limit)
        url = adapter.search_url(query)
        print(f"adapter : {adapter.name} / {adapter.display_name}")
        print(f"search  : {url}")

        page = handle.session.page
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_timeout(3000)

        print(f"final   : {page.url}")
        print(f"title   : {page.title()}")
        print(f"logged  : {adapter._logged_in(handle)}")

        L = adapter.L
        print("\n-- 卡片候选命中数 --")
        for sel in L.CARD_SELECTORS:
            try:
                n = len(page.query_selector_all(sel))
            except Exception as exc:  # noqa: BLE001
                n = f"err:{exc}"
            print(f"  {sel:46s} {n}")

        print("\n-- 字段候选命中数（限第一张卡片）--")
        cards = adapter._cards(page)
        print(f"  cards = {len(cards)}")
        if cards:
            card = cards[0]
            for label in ("TITLE", "SALARY", "COMPANY", "AREA", "TAGS", "LINK", "PUBLISH"):
                for sel in getattr(L, label, []) or []:
                    try:
                        node = card.query_selector(sel)
                        text = (node.inner_text() or "").strip().replace("\n", " ")[:40] if node else ""
                    except Exception:  # noqa: BLE001
                        text = "<err>"
                    print(f"  {label:8s} {sel:48s} {'HIT' if text else '-':4s} {text}")

            print("\n-- 卡片解析结果 --")
            parsed = [adapter._parse_card(c, args.city) for c in cards[:5]]
            for raw in parsed:
                if raw is None:
                    print("  <解析失败>")
                else:
                    print(
                        f"  {raw.title[:20]:22s} | {raw.company[:14]:16s} | {raw.salary_text:12s} | "
                        f"{raw.city}/{raw.district} | {raw.exp_req}/{raw.edu_req} | {raw.url}"
                    )

            if args.category:
                html = card.inner_html()[:1500]
                print("\n-- 第一张卡片 innerHTML(1500) --\n" + html)

        # 落快照，改版排查用
        config.LOG_DIR.mkdir(parents=True, exist_ok=True)
        out = config.LOG_DIR / f"probe-{adapter.name}.html"
        out.write_text(page.content(), encoding="utf-8")
        print(f"\nsnapshot: {out}")

        # 风控提示自查
        body = ""
        try:
            body = page.inner_text("body")[:300]
        except Exception:  # noqa: BLE001
            pass
        for kw in getattr(L, "BLOCK_TEXT_KEYWORDS", ()):
            if kw in body:
                print(f"!! 页面出现拦截文案：{kw}")

        if args.category:
            print("\nbody 前 300 字：", json.dumps(body, ensure_ascii=False))
    finally:
        if not args.keep:
            handle.close()
        else:
            print("\n浏览器保持打开（--keep），排查完自己关掉")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())