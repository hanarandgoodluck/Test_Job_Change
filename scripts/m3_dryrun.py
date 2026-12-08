"""M3 干跑：真浏览器跑一遍 search()，只打印解析结果，不写库。

    python scripts/m3_dryrun.py zhaopin --limit 5
    python scripts/m3_dryrun.py job51 --limit 5 --keyword 测试
    python scripts/m3_dryrun.py liepin --limit 5

必须先停掉 7788 服务（同一个 profile 不能两个进程用）。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config  # noqa: E402
from app.collectors.base import TrackQuery  # noqa: E402
from app.collectors.browser import SessionHandle  # noqa: E402
from app.collectors.registry import get_adapter  # noqa: E402
from app.engine.normalize import parse_salary, to_job_row  # noqa: E402


def progress(pct: int, msg: str) -> None:
    print(f"  [{pct:3d}%] {msg}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("platform")
    ap.add_argument("--keyword", default="python")
    ap.add_argument("--city", default="重庆")
    ap.add_argument("--limit", type=int, default=5)
    args = ap.parse_args()

    adapter = get_adapter(args.platform)
    handle = SessionHandle(config.BROWSER_DIR)
    try:
        raws = adapter.search(
            handle,
            TrackQuery(keyword=args.keyword, city=args.city, limit=args.limit),
            progress,
        )
        print(f"\n抓到 {len(raws)} 条：")
        for raw in raws:
            row = to_job_row(raw, source_keyword=args.keyword)
            lo, hi = parse_salary(raw.salary_text)
            print(
                f"- {raw.title[:24]:26s} | {raw.company[:16]:18s} | {raw.salary_text:12s} "
                f"({lo}-{hi}) | {raw.city}/{raw.district} | {raw.exp_req}/{raw.edu_req} "
                f"| skills={len(raw.tags)} jd={len(raw.jd_text)}字 | {raw.url[:60]}"
            )
            print(f"    raw_hash={row['raw_hash'][:8]} detail_fetched_at={row['detail_fetched_at']}")
    finally:
        handle.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())