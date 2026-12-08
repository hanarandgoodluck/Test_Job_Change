"""排查详情页风控：打开一个 URL，报告命中的验证选择器、页面标题与首屏文字。

    python scripts/m3_check_detail.py job51 https://jobs.51job.com/all/172590589.html
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config  # noqa: E402
from app.collectors.browser import SessionHandle  # noqa: E402
from app.collectors.registry import get_adapter  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("platform")
    ap.add_argument("url")
    args = ap.parse_args()

    adapter = get_adapter(args.platform)
    L = adapter.L
    handle = SessionHandle(config.BROWSER_DIR)
    try:
        page = handle.session.page
        page.goto(args.url, wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        print("最终 URL:", page.url)
        print("标题:", page.title())
        for sel in getattr(L, "VERIFY_SELECTORS", []):
            try:
                node = page.query_selector(sel)
            except Exception as exc:  # noqa: BLE001
                print(f"  {sel} -> 选择器异常 {exc}")
                continue
            if node:
                text = ""
                try:
                    text = (node.inner_text() or "")[:80].replace("\n", " ")
                except Exception:  # noqa: BLE001
                    pass
                box = node.bounding_box()
                print(f"  命中 {sel} | 文本={text!r} | 可见={bool(box)} | box={box}")
        body = (page.inner_text("body") or "")[:300].replace("\n", " ")
        print("首屏文字:", body)
        print("快照:", handle.session.snapshot(f"{args.platform}-check"))
    finally:
        handle.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())