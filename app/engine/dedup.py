"""跨平台/同平台重复岗位归组。

判据（设计文档第 10 节）：company_key 相同 + 同城 + 标题 Jaccard ≥ 0.85 + 薪资区间重叠。
四条同时满足才算同一岗位，宁可漏合并也不要把「同公司不同岗」并掉。

代表岗位取 first_seen_at 最早的一条，列表里折叠显示「另 N 个平台在招」。
"""

import hashlib
import re

from ..db.conn import connect
from .normalize import now_text

TITLE_THRESHOLD = 0.85


def _title_tokens(title: str) -> set[str]:
    text = (title or "").lower()
    # 括号里的补充说明对判重没帮助（"（可应届）"这种）
    text = re.sub(r"[（(][^）)]*[）)]", "", text)
    text = re.sub(r"[^\w\u4e00-\u9fff]+", "", text)
    if not text:
        return set()
    # 中文按 2-gram，英文/数字按整段
    tokens = set(re.findall(r"[a-z0-9]+", text))
    chinese = re.sub(r"[a-z0-9]+", "", text)
    tokens |= {chinese[i : i + 2] for i in range(len(chinese) - 1)} or {chinese}
    return tokens


def title_similarity(a: str, b: str) -> float:
    ta, tb = _title_tokens(a), _title_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _salary_overlap(a: dict, b: dict) -> bool:
    a_low, a_high = a.get("salary_min"), a.get("salary_max")
    b_low, b_high = b.get("salary_min"), b.get("salary_max")
    if not a_low or not b_low:
        return True  # 有一边没写薪资，不因为薪资否决
    a_high = a_high or a_low
    b_high = b_high or b_low
    return a_low <= b_high and b_low <= a_high


def rebuild_groups() -> dict:
    conn = connect()
    conn.row_factory = lambda cur, row: dict(zip([c[0] for c in cur.description], row))
    try:
        jobs = [dict(r) for r in conn.execute("SELECT id, company_key, city, title, salary_min, salary_max, first_seen_at FROM job WHERE is_active = 1")]

        # 先按 company_key + 城市分桶，桶内两两比较（桶一般很小）
        buckets: dict[tuple[str, str], list[dict]] = {}
        for job in jobs:
            buckets.setdefault((job["company_key"] or "", job["city"] or ""), []).append(job)

        conn.execute("DELETE FROM job_dup_group")
        groups = 0
        merged = 0
        for (company_key, city), bucket in buckets.items():
            if len(bucket) < 2:
                continue
            parent = list(range(len(bucket)))

            def find(i: int) -> int:
                while parent[i] != i:
                    parent[i] = parent[parent[i]]
                    i = parent[i]
                return i

            for i in range(len(bucket)):
                for j in range(i + 1, len(bucket)):
                    if find(i) == find(j):
                        continue
                    if (
                        title_similarity(bucket[i]["title"], bucket[j]["title"]) >= TITLE_THRESHOLD
                        and _salary_overlap(bucket[i], bucket[j])
                    ):
                        parent[find(j)] = find(i)

            clusters: dict[int, list[dict]] = {}
            for idx in range(len(bucket)):
                clusters.setdefault(find(idx), []).append(bucket[idx])

            ts = now_text()
            for members in clusters.values():
                if len(members) < 2:
                    continue
                primary = min(members, key=lambda m: (m["first_seen_at"] or "", m["id"]))
                group_key = hashlib.sha1(
                    f"{company_key}|{city}|{primary['id']}".encode("utf-8")
                ).hexdigest()[:16]
                for member in members:
                    conn.execute(
                        "INSERT OR IGNORE INTO job_dup_group (group_key, job_id, is_primary, created_at) VALUES (?, ?, ?, ?)",
                        (group_key, member["id"], 1 if member["id"] == primary["id"] else 0, ts),
                    )
                groups += 1
                merged += len(members) - 1

        conn.commit()
        return {"groups": groups, "merged": merged, "scanned": len(jobs)}
    finally:
        conn.close()