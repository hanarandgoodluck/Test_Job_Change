"""公司页探活：看看 Boss 公司主页上到底有什么，尤其是员工评价与工商信息。

    .\.venv\Scripts\python.exe scripts\probe_company.py            # 用库里第一条岗位的公司名去搜
    .\.venv\Scripts\python.exe scripts\probe_company.py <url>      # 直接打开公司页
"""

import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import config  # noqa: E402
from app.collectors.browser import BrowserSession  # noqa: E402
from app.db.conn import connect  # noqa: E402

CANDIDATES = {
    "公司名": [".company-name", "h1", ".info-name", ".name"],
    "规模/融资/行业": [".company-info p", ".sider-company p", ".company-tag-list li", ".job-sec-company p"],
    "公司介绍": [".company-intro", ".job-sec-text", ".introduce", ".company-detail .text"],
    "员工评价": [".company-evaluate", ".evaluate-box", ".score-box", ".company-score", ".grade-box"],
    "在招职位": [".job-list", ".job-card-wrapper", ".position-list li"],
    "工商信息": [".business-info", ".level-list li", ".company-business"],
}


def dump(page, label: str) -> None:
    print(f"\n[{label}]")
    for name, sels in CANDIDATES.items():
        print(f"  -- {name}")
        for sel in sels:
            try:
                nodes = page.query_selector_all(sel)
            except Exception as exc:  # noqa: BLE001
                print(f"     {sel:<28} 报错 {exc}")
                continue
            if not nodes:
                continue
            texts = [(n.inner_text() or "").strip().replace("\n", " | ")[:120] for n in nodes[:4]]
            print(f"     {sel:<28} {len(nodes)} 命中")
            for t in texts:
                if t:
                    print(f"        · {t}")


def main() -> None:
    session = BrowserSession(config.BROWSER_DIR)
    try:
        session.ensure_started()
        page = session.page

        arg = sys.argv[1] if len(sys.argv) > 1 else ""
        if arg.startswith("http"):
            targets = [arg]
        else:
            conn = connect()
            row = conn.execute(
                "SELECT company FROM job WHERE detail_fetched_at IS NOT NULL ORDER BY id LIMIT 1"
            ).fetchone()
            conn.close()
            name = row["company"]
            search = f"https://www.zhipin.com/gongsi/?query={quote(name)}"
            print(f"先用公司名搜：{name} → {search}")
            page.goto(search, wait_until="domcontentloaded")
            page.wait_for_timeout(2500)
            links = page.evaluate(
                """
                () => Array.from(document.querySelectorAll('a[href*="/gongsi/"]'))
                        .slice(0, 12)
                        .map(a => ({t: (a.innerText || '').trim().replace(/\\n/g, ' | ').slice(0, 60),
                                    h: a.getAttribute('href')}))
                """
            )
            print("搜索页命中的公司链接：")
            for item in links:
                print(f"  · {item['t']} -> {item['h']}")
            targets = links and [f"https://www.zhipin.com{links[0]['h']}"] or []

        for url in targets[:1]:
            print(f"\n打开公司页：{url}")
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_timeout(2600)
            print(f"实际停在：{page.url}")
            dump(page, "公司页")
            config.LOG_DIR.mkdir(parents=True, exist_ok=True)
            path = config.LOG_DIR / "company-probe.html"
            path.write_text(page.content(), encoding="utf-8")
            print(f"\n整页快照：{path}")
    finally:
        session.close()
        print("浏览器已关闭")


if __name__ == "__main__":
    main()