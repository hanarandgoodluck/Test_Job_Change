"""patchright 启动自检：用本机 Chrome 起一个持久化上下文，确认驱动可用。

用法：.venv\\Scripts\\python.exe scripts\\browser_check.py
只开一个空白页，2 秒后自动关闭，不会碰任何招聘网站。
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> int:
    from patchright.sync_api import sync_playwright

    profile = Path(tempfile.gettempdir()) / "zeqi-browser-check"
    profile.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as pw:
        try:
            ctx = pw.chromium.launch_persistent_context(
                user_data_dir=str(profile),
                channel="chrome",
                headless=False,
                no_viewport=True,
            )
        except Exception as exc:
            print(f"[FAIL] 启动失败：{exc}")
            print("提示：确认本机已安装 Google Chrome；或改用 channel='msedge'。")
            return 1

        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("about:blank")
        print(f"[OK] Chrome 已启动  version={ctx.browser.version if ctx.browser else 'n/a'}")
        print(f"[OK] 页面数={len(ctx.pages)}  标题={page.title()!r}")
        ctx.close()

    print("\npatchright 可用。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())