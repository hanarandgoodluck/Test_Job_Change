"""M2.7 自测：公司页聚合 + 接口 + 对比。

跑法（服务需要在跑，脚本只打接口，不碰浏览器）：

    python scripts/m27_selftest.py
    python scripts/m27_selftest.py --base http://127.0.0.1:7788

覆盖：
1. /api/companies 清单结构与 summary
2. 排序 / 行业筛选 / 关键词 / 只看有工商资料
3. /api/companies/<key> 档案页（含 job_list，字段与岗位表一致）
4. /api/companies/compare 两家、四家、超限、共同技能
5. 404 与参数校验
6. 聚合口径自检：best_score 等于该公司岗位最高分；skills 里没有经验/学历标签
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:7788"
FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}{(' — ' + detail) if detail else ''}")
        FAILED.append(name)


def get(path: str, **params) -> tuple[int, dict]:
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params, doseq=True)
    req = urllib.request.Request(url)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8"))
        except Exception:
            return e.code, {}


def main() -> int:
    global BASE
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=BASE)
    BASE = ap.parse_args().base.rstrip("/")

    print(f"target: {BASE}")

    print("\n[1] 清单结构与 summary")
    code, body = get("/api/companies", page=1, size=5)
    check("GET /api/companies 200", code == 200, f"code={code}")
    data = body.get("data") or {}
    items = data.get("items") or []
    summary = data.get("summary") or {}
    check("返回 5 条", len(items) == 5, f"len={len(items)}")
    check("total > 0", (data.get("total") or 0) > 0)
    for k in ("companies", "enriched", "failed", "avg_best", "industries"):
        check(f"summary.{k} 存在", k in summary)
    check("companies == total", summary.get("companies") == data.get("total"))
    row = items[0] if items else {}
    need = ("key", "name", "jobs", "active_jobs", "best_score", "best_grade", "salary_p50")
    check("单行字段齐全", all(k in row for k in need), f"缺 {[k for k in need if k not in row]}")
    check("不带内部字段（下划线开头）", not any(k.startswith("_") for k in row))
    check("intro 不随清单下发", "intro" not in row)
    check("industries 是 name/count 结构", bool(summary.get("industries")) and
          all({"name", "count"} <= set(i) for i in summary["industries"][:3]))

    print("\n[2] 排序与筛选")
    _, by_score = get("/api/companies", page=1, size=10, sort="score")
    scores = [i["best_score"] for i in (by_score.get("data") or {}).get("items", []) if i["best_score"]]
    check("sort=score 降序", scores == sorted(scores, reverse=True), str(scores))

    _, by_salary = get("/api/companies", page=1, size=10, sort="salary")
    p50 = [i["salary_p50"] for i in (by_salary.get("data") or {}).get("items", []) if i["salary_p50"]]
    check("sort=salary 降序", p50 == sorted(p50, reverse=True))

    _, by_jobs = get("/api/companies", page=1, size=10, sort="jobs")
    act = [i["active_jobs"] for i in (by_jobs.get("data") or {}).get("items", [])]
    check("sort=jobs 降序", act == sorted(act, reverse=True))

    ind = summary["industries"][0]["name"]
    _, filt = get("/api/companies", page=1, size=50, industry=ind)
    fitems = (filt.get("data") or {}).get("items", [])
    check(f"industry={ind} 全命中", bool(fitems) and all(i["industry"] == ind for i in fitems))
    check("行业筛选后 total == 行业计数",
          (filt.get("data") or {}).get("total") == summary["industries"][0]["count"],
          f"{(filt.get('data') or {}).get('total')} vs {summary['industries'][0]['count']}")

    _, enr = get("/api/companies", page=1, size=200, enriched=1)
    eitems = (enr.get("data") or {}).get("items", [])
    check("只有已补全", bool(eitems) and all(i["enriched_at"] for i in eitems))
    check("已补全数 == summary.enriched",
          len(eitems) == summary.get("enriched"), f"{len(eitems)} vs {summary.get('enriched')}")

    name_kw = (items[0]["name"] or "")[:2]
    _, kw = get("/api/companies", page=1, size=20, q=name_kw)
    check(f"关键词 {name_kw} 命中", any(name_kw in i["name"] for i in ((kw.get("data") or {}).get("items") or [])))

    print("\n[3] 公司档案")
    key = items[0]["key"]
    code, page = get(f"/api/companies/{urllib.parse.quote(key)}")
    cdata = page.get("data") or {}
    check("GET /api/companies/<key> 200", code == 200, f"code={code}")
    check("job_list 存在且是列表", isinstance(cdata.get("job_list"), list))
    check("job_list 长度 == jobs", len(cdata.get("job_list") or []) == cdata.get("jobs"),
          f"{len(cdata.get('job_list') or [])} vs {cdata.get('jobs')}")
    if cdata.get("job_list"):
        j = cdata["job_list"][0]
        check("岗位行带 score_grade/score_total", "score_grade" in j and "score_total" in j)
        best = max((x.get("score_total") or 0) for x in cdata["job_list"])
        check("best_score == 岗位最高分", abs((cdata.get("best_score") or 0) - best) < 0.05,
              f"{cdata.get('best_score')} vs {best}")
    check("skills 不含经验/学历",
          not any(s["name"].endswith("年") or s["name"] in {"本科", "大专", "硕士", "博士"}
                  for s in (cdata.get("skills") or [])),
          str([s["name"] for s in (cdata.get("skills") or [])]))

    code404, body404 = get("/api/companies/" + urllib.parse.quote("这家公司不存在-xyz"))
    check("不存在的公司 404", code404 == 404, f"code={code404}")
    check("404 有中文 message", bool((body404 or {}).get("message")))

    print("\n[4] 公司对比")
    keys = [i["key"] for i in items[:2]]
    code, cmp2 = get("/api/companies/compare", keys=",".join(keys))
    cdata2 = cmp2.get("data") or {}
    check("两家对比 200", code == 200, f"code={code}")
    check("返回两家", len(cdata2.get("companies") or []) == 2)
    check("带 shared_skills", isinstance(cdata2.get("shared_skills"), list))
    check("对比项带岗位示例", all("job_samples" in c for c in (cdata2.get("companies") or [])))

    _, all_c = get("/api/companies", page=1, size=4, sort="score")
    four = [i["key"] for i in ((all_c.get("data") or {}).get("items") or [])]
    code4, cmp4 = get("/api/companies/compare", keys=",".join(four))
    check("四家对比 200", code4 == 200 and len((cmp4.get("data") or {}).get("companies") or []) == 4)

    _, five_c = get("/api/companies", page=1, size=5, sort="score")
    five = [i["key"] for i in ((five_c.get("data") or {}).get("items") or [])]

    code1, _ = get("/api/companies/compare", keys=keys[0])
    check("只给 1 家被拒", code1 != 200, f"code={code1}")
    code5, _ = get("/api/companies/compare", keys=",".join(five))
    check("超过 4 家被拒", code5 != 200, f"code={code5}")

    code_dup, cmp_dup = get("/api/companies/compare", keys=",".join(four + [four[0]]))
    check("重复 key 去重后仍可对比",
          code_dup == 200 and len((cmp_dup.get("data") or {}).get("companies") or []) == 4,
          f"code={code_dup}")

    print("\n[5] 参数校验")
    code_bad, _ = get("/api/companies", sort="不存在的排序")
    check("非法 sort 被拒或不报 500", code_bad in (200, 400), f"code={code_bad}")
    code_big, big = get("/api/companies", size=500)
    check("size 上限生效", len(((big.get("data") or {}).get("items") or [])) <= 200,
          f"len={len(((big.get('data') or {}).get('items') or []))}")

    print()
    if FAILED:
        print(f"失败 {len(FAILED)} 项：")
        for f in FAILED:
            print(f"  - {f}")
        return 1
    print("M2.7 自测全绿")
    return 0


if __name__ == "__main__":
    sys.exit(main())