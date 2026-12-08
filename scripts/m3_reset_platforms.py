"""清掉 M3 首轮试采的三平台数据（含平台混进来的「推荐位」岗位），便于重新采一遍。

    python scripts/m3_reset_platforms.py            # 只清 zhaopin / job51 / liepin
    python scripts/m3_reset_platforms.py boss       # 指定平台

只删指定平台的 job 行与其评分，不动 Boss 的历史数据。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import connect  # noqa: E402
from app.engine import dedup, score  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("platforms", nargs="*", default=["zhaopin", "job51", "liepin"])
    args = ap.parse_args()

    conn = connect()
    try:
        for platform in args.platforms:
            ids = [r[0] for r in conn.execute("SELECT id FROM job WHERE platform = ?", (platform,))]
            if not ids:
                print(f"{platform}: 没有数据")
                continue
            marks = ",".join("?" * len(ids))
            conn.execute(f"DELETE FROM job_score WHERE job_id IN ({marks})", ids)
            conn.execute(f"DELETE FROM job_score_history WHERE job_id IN ({marks})", ids)
            conn.execute(f"DELETE FROM job_dup_group WHERE job_id IN ({marks})", ids)
            conn.execute("DELETE FROM job_raw WHERE platform = ?", (platform,))
            conn.execute(f"DELETE FROM job WHERE id IN ({marks})", ids)
            conn.commit()
            print(f"{platform}: 已删 {len(ids)} 条")
    finally:
        conn.close()

    print("归组：", dedup.rebuild_groups())
    print("重算：", score.recalc_all())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())