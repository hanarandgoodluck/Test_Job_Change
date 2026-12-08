"""M3 详情页干跑：直接给一个详情页 URL，看能不能解析出 JD。

    python scripts/m3_detail.py job51 https://jobs.51job.com/all/172590589.html
    python scripts/m3_detail.py liepin https://www.liepin.com/job/1986698319.shtml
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
    handle = SessionHandle(config.BROWSER_DIR)
    try:
        data = adapter.fetch_detail(handle, args.url)
        jd = data.get("jd_text") or ""
        print(f"\nJD {len(jd)} 字 | 福利={data.get('welfare')} | 技能={data.get('skills')}")
        print(f"地址={data.get('address')!r}")
        print("---- JD 前 400 字 ----")
        print(jd[:400])
    finally:
        handle.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())