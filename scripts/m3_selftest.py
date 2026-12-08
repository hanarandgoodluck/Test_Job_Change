"""M3 自测：四平台适配器的解析口径 + 采集相关接口。

分两段：
  A. 离线段（不需要服务、不需要浏览器）：薪资解析、智联首屏 JSON、51job 埋点字段、
     猎聘文案正则、噪声过滤、适配器注册表。
  B. 在线段（服务在跑才测）：/api/collect/platforms、按平台维度的待补详情、参数校验。

跑法：

    python scripts/m3_selftest.py            # A 段全跑，B 段尽力而为
    python scripts/m3_selftest.py --offline  # 只跑 A 段
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.collectors.base import RawJob, TrackQuery  # noqa: E402
from app.collectors.liepin import AREA_RE, EDU_KEYWORDS, EXP_RE, JOB_ID_RE, SALARY_RE  # noqa: E402
from app.collectors.listpage import ListPageAdapter  # noqa: E402
from app.collectors.locators import liepin as LLP  # noqa: E402
from app.collectors.registry import get_adapter, platforms  # noqa: E402
from app.collectors.zhaopin import extract_initial_state  # noqa: E402
from app.engine.normalize import parse_salary  # noqa: E402

FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}{(' — ' + detail) if detail else ''}")
        FAILED.append(name)


# ---------------- A. 离线段 ----------------


def test_salary() -> None:
    print("薪资解析（含混用单位）")
    cases = {
        "1.5-2.5万": (15000, 25000),
        "9千-1.4万": (9000, 14000),   # 51job 最爱写的形态，早先会算成 9万
        "8千-1.2万·13薪": (8000, 12000),
        "3-4千": (3000, 4000),
        "15-25K": (15000, 25000),
        "20-30万·年": (16667, 25000),
        "4000-5000元": (4000, 5000),
        "30-35元/时": (None, None),    # 时薪不折算
    }
    for text, expect in cases.items():
        got = parse_salary(text)
        check(f"parse_salary({text!r}) = {expect}", got == expect, f"实际 {got}")


def test_zhaopin_state() -> None:
    print("智联首屏 JSON")
    html = (
        '<html><script>window.x=1</script>'
        '<script>__INITIAL_STATE__={"positionList":[{"jobId":123456,'
        '"name":"测试工程师","salary60":"1-1.5万","salaryReal":"10001-15001",'
        '"companyName":"某某科技","workCity":"重庆","cityDistrict":"渝北",'
        '"workingExp":"3-5年","education":"本科","skillLabel":[{"value":"Python"},{"value":"JMeter"}],'
        '"positionURL":"https://www.zhaopin.com/jobdetail/CC123456.htm",'
        '"jobDetailData":{"position":{"desc":{"description":"负责接口自动化"}}}}]};</script></html>'
    )
    state = extract_initial_state(html)
    check("能抠出 __INITIAL_STATE__", bool(state))
    items = (state or {}).get("positionList") or []
    check("positionList 有 1 条", len(items) == 1)
    if items:
        it = items[0]
        check("标题/薪资/城市映射正常", (it["name"], it["salary60"], it["workCity"]) == ("测试工程师", "1-1.5万", "重庆"))
        check("技能标签在 skillLabel 里", [x["value"] for x in it["skillLabel"]] == ["Python", "JMeter"])

    # 花括号出现在字符串里时不能提前结束
    tricky = '<script>__INITIAL_STATE__={"positionList":[{"name":"a}b"}]};</script>'
    st = extract_initial_state(tricky)
    check("字符串里的 } 不会截断 JSON", bool(st) and st["positionList"][0]["name"] == "a}b")

    check("没有 __INITIAL_STATE__ 时返回 None", extract_initial_state("<html></html>") is None)


def test_liepin_regex() -> None:
    print("猎聘卡片文案")
    flat = "IT工程师【南京-江宁区】急聘10-20k3-5年本科特锐祥电气机械/器材1-49人"
    check("薪资 10-20k", (SALARY_RE.search(flat).group(0) if SALARY_RE.search(flat) else "") == "10-20k")
    area = AREA_RE.search(flat)
    check("地区取【】里的内容", (area.group(1) if area else "") == "南京-江宁区")
    exp = EXP_RE.search(flat)
    check("经验 3-5年", (exp.group(1) if exp else "") == "3-5年")
    check("学历 本科", next((k for k in EDU_KEYWORDS if k in flat), "") == "本科")
    check("岗位 id 从 /job/xxx.shtml 取", JOB_ID_RE.search("https://www.liepin.com/job/1986807397.shtml").group(1) == "1986807397")
    check("岗位 id 也认 /a/xxx.shtml", JOB_ID_RE.search("https://www.liepin.com/a/1234567.shtml").group(1) == "1234567")
    check("猎聘重庆码是 040（不是 060020=南京）", LLP.CITY_CODES["重庆"] == "040", LLP.CITY_CODES["重庆"])
    check("猎聘稳定类名不含构建哈希", all("_" not in s for s in LLP.CARD_SELECTORS[:1]))


def test_relevance() -> None:
    print("噪声过滤（平台的推荐位）")
    adapter = get_adapter("liepin")
    q = TrackQuery(keyword="软件测试", city="重庆", limit=20)

    def raw(title: str, city: str, tags: list[str] | None = None) -> RawJob:
        return RawJob(
            platform="liepin",
            platform_job_id="1",
            title=title,
            company="x",
            url="",
            salary_text="",
            city=city,
            district="",
            exp_req="",
            edu_req="",
            tags=tags or [],
        )

    check("同城同词：留", adapter._relevant(raw("软件测试工程师", "重庆"), q))
    check("同城改写：留（测试开发对上 2 字窗）", adapter._relevant(raw("测试开发工程师", "重庆"), q))
    check("异城（上海客服混进来）：丢", not adapter._relevant(raw("办公室客服", "上海"), q))
    check("同城无关岗（资深分镜师）：丢", not adapter._relevant(raw("资深分镜师", "重庆"), q))
    check("全国搜索不按城市过滤", adapter._relevant(raw("资深分镜师", "重庆"), TrackQuery(keyword="", city="全国", limit=20)))


def test_registry() -> None:
    print("适配器注册表")
    names = platforms()
    for p in ("boss", "zhaopin", "job51", "liepin"):
        check(f"{p} 已注册", p in names, str(names))
    check("智联支持首屏 JSON（有自己的 search）", getattr(get_adapter("zhaopin"), "_from_state", None) is not None)
    check("51job 详情节奏已放慢", get_adapter("job51").detail_wait[0] >= 9.0)
    check("四个适配器的城市码表互不相同", len({id(get_adapter(p).L.CITY_CODES) for p in ("zhaopin", "job51", "liepin")}) == 3)
    check("列表型适配器都实现了 search_url", all(hasattr(get_adapter(p), "search_url") for p in ("zhaopin", "job51", "liepin")))


# ---------------- B. 在线段 ----------------

BASE = "http://127.0.0.1:7788"


def get(path: str, **params) -> tuple[int, dict]:
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(urllib.request.Request(url), timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8"))
        except Exception:  # noqa: BLE001
            return e.code, {}
    except Exception:  # noqa: BLE001
        return 0, {}


def test_api() -> None:
    print("接口（需要服务在跑）")
    status, data = get("/api/collect/platforms")
    if status == 0:
        print("  skip 服务没起，跳过在线段")
        return
    check("/collect/platforms 返回 4 个平台", set((data.get("data") or {}).get("platforms") or []) >= {"boss", "zhaopin", "job51", "liepin"})

    status, data = get("/api/collect/pending", platform="liepin")
    liepin_payload = data.get("data") or {}
    check(
        "待补详情可按平台查",
        status == 200 and {"done", "total", "pending", "failed"} <= set(liepin_payload),
        str(liepin_payload),
    )

    # 智联的 JD 在列表页一次性就拿到了，所以它的「待补详情」应该接近 0；
    # 猎聘必须开详情页（且要登录），待补数应该 > 0。这条同时验证了平台隔离没串。
    status, data = get("/api/collect/pending", platform="zhaopin")
    zhaopin_payload = data.get("data") or {}
    check(
        "智联列表自带 JD，待补数应为 0",
        zhaopin_payload.get("pending", -1) == 0,
        str(zhaopin_payload),
    )
    check(
        "猎聘待补数 > 0（详情页才有 JD）",
        (liepin_payload.get("pending") or 0) > 0,
        str(liepin_payload),
    )

    status, data = get("/api/jobs", page=1, size=5)
    items = (data.get("data") or {}).get("items") or []
    check("/api/jobs 返回岗位", status == 200 and len(items) > 0)
    if items:
        plats = {i.get("platform") for i in items}
        check("岗位带 platform 字段", all(i.get("platform") for i in items), str(plats))


def main() -> int:
    global BASE

    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="只跑离线段")
    ap.add_argument("--base", default=BASE)
    args = ap.parse_args()

    BASE = args.base.rstrip("/")

    test_salary()
    test_zhaopin_state()
    test_liepin_regex()
    test_relevance()
    test_registry()
    if not args.offline:
        test_api()

    print()
    if FAILED:
        print(f"FAILED {len(FAILED)}: {', '.join(FAILED)}")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())