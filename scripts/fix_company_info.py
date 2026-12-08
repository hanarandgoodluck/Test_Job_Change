"""修公司档案里被「分隔符丢失」污染的三段。

Boss 公司页头部是三段（规模 / 融资 / 行业）用 <em>·</em> 隔开，偶尔样式
把分隔符吃掉，textContent 会拼成「1000-9999人汽车研发/制造」。采集侧已经
按模式各自兜底，但早期落库的行 size 还带着行业尾巴。这里重算一遍：

    python scripts/fix_company_info.py --dry-run
    python scripts/fix_company_info.py
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config  # noqa: E402
from app.db.conn import connect  # noqa: E402

SIZE = re.compile(r"^(\d{1,5}-\d{1,5}人|\d{1,5}人以上|10000人以上|少于\d{1,5}人)$")
STAGE = re.compile(r"^(已上市|不需要融资|未融资|天使轮|战略融资|[A-D]轮(?:及以上)?)$")


def clean(size: str | None, stage: str | None, industry: str | None):
    size, stage, industry = (size or "").strip(), (stage or "").strip(), (industry or "").strip()

    # size 里粘着行业：「10000人以上互联网」
    if size:
        m = SIZE.search(size) or re.search(r"\d{1,5}-\d{1,5}人|\d{1,5}人以上|少于\d{1,5}人", size)
        if m:
            token = m.group(0) if not m.groups() else m.group(1)
            rest = size.replace(token, "").strip(" ·")
            if rest and not industry:
                industry = rest
            size = token
    # stage 里粘着人数与行业：「已上市10000人以上互联网」
    if stage:
        m = STAGE.search(stage)
        if not m:
            m2 = re.search(r"(已上市|不需要融资|未融资|天使轮|战略融资|[A-D]轮(?:及以上)?)", stage)
            if m2:
                rest = stage.replace(m2.group(1), "").strip(" ·")
                if not size:
                    ms = SIZE.search(rest) or re.search(r"\d{1,5}-\d{1,5}人|\d{1,5}人以上|少于\d{1,5}人", rest)
                    if ms:
                        size = ms.group(0) if not ms.groups() else ms.group(1)
                        rest = rest.replace(size, "").strip(" ·")
                if rest and not industry:
                    industry = rest
                stage = m2.group(1)
    return size or None, stage or None, industry or None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    with connect() as conn:
        rows = conn.execute(
            "SELECT company_key, name, size, stage, industry FROM company"
        ).fetchall()
        changed = []
        for key, name, size, stage, industry in rows:
            ns, nst, ni = clean(size, stage, industry)
            if (ns, nst, ni) != (size or None, stage or None, industry or None):
                changed.append((key, name, (size, stage, industry), (ns, nst, ni)))

        for key, name, old, new in changed:
            print(f"{name}: {old} -> {new}")
        print(f"待修 {len(changed)} / {len(rows)} 家  db={config.DB_PATH}")

        if not args.dry_run and changed:
            for key, _, _, new in changed:
                conn.execute(
                    "UPDATE company SET size=?, stage=?, industry=? WHERE company_key=?",
                    (new[0], new[1], new[2], key),
                )
            conn.commit()
            print("已写回")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())