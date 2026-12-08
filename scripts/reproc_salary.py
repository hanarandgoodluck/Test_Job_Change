r"""重算已入库岗位的薪资字段。

两种用法：
  1. 修好解析规则后，把老数据按新规则重算（不必重新采集）
  2. Boss 若换了字体映射，先改 normalize.decode_font_digits，再跑这个

    .\.venv\Scripts\python.exe scripts\reproc_salary.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db.conn import connect  # noqa: E402
from app.engine.normalize import (  # noqa: E402
    decode_font_digits,
    parse_salary,
    parse_salary_months,
)


def main() -> None:
    conn = connect()
    rows = conn.execute("SELECT id, salary_text, salary_min, salary_max, salary_months FROM job").fetchall()

    changed = 0
    for row in rows:
        job_id, text = row[0], row[1]
        clean = decode_font_digits(text)
        low, high = parse_salary(clean)
        months = parse_salary_months(clean)
        if (text, row[2], row[3], row[4]) != (clean, low, high, months):
            conn.execute(
                "UPDATE job SET salary_text = ?, salary_min = ?, salary_max = ?, salary_months = ? WHERE id = ?",
                (clean, low, high, months, job_id),
            )
            changed += 1

    conn.commit()
    total = conn.execute("SELECT COUNT(*) FROM job").fetchone()[0]
    unparsed = conn.execute("SELECT COUNT(*) FROM job WHERE salary_min IS NULL").fetchone()[0]
    conn.close()

    print(f"共 {total} 条，更新 {changed} 条，仍无法解析 {unparsed} 条")
    if unparsed:
        print("  无法解析的多为「面议」或纯日薪，属正常；若全是数字乱码，检查字体映射")


if __name__ == "__main__":
    main()