r"""Boss 详情页探活：打开一条真实岗位，看看 JD、公司信息、福利都在哪个节点。

    .\.venv\Scripts\python.exe scripts\probe_detail.py
    .\.venv\Scripts\python.exe scripts\probe_detail.py https://www.zhipin.com/job_detail/xxx.html

只读，不改库。会把整页 HTML 落到 data/logs/detail-probe.html 方便对照。
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import config  # noqa: E402
from app.collectors.browser import BrowserSession  # noqa: E402
from app.db.conn import connect  # noqa: E402

CANDIDATES = {
    "JD 正文": [
        ".job-sec-text",
        ".job-detail-section .text",
        ".job-detail .text",
        ".job-sec .text",
        "div.job-sec-text",
    ],
    "福利标签": [".job-tags span", ".job-keyword-list li", ".job-keyword-list span", ".tag-list li"],
    "公司名": [".company-info .name", ".sider-company .name", ".job-sec-company .name", "a.company-name"],
    "公司规模/融资/行业": [".company-info p", ".sider-company p", ".job-sec-company p", ".company-tag-list li"],
    "工作地址": [".location-address", ".job-location .location-address", ".job-address"],
    "岗位标签": [".job-keyword-list li", ".job-tags span"],
}


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else None
    if not url:
        conn = connect()
        row = conn.execute("SELECT url FROM job WHERE url != '' ORDER BY id LIMIT 1").fetchone()
        conn.close()
        if not row:
            print("库里没有带 url 的岗位，先采集一批")
            return
        url = row["url"]

    print(f"目标：{url}")
    session = BrowserSession(config.BROWSER_DIR)
    try:
        session.ensure_started()
        page = session.page
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        print(f"实际停在：{page.url}")

        for label, selectors in CANDIDATES.items():
            print(f"\n[{label}]")
            for sel in selectors:
                try:
                    nodes = page.query_selector_all(sel)
                except Exception as exc:  # noqa: BLE001
                    print(f"  {sel:<34} 报错 {exc}")
                    continue
                if not nodes:
                    print(f"  {sel:<34} 0")
                    continue
                texts = [(n.inner_text() or "").strip().replace("\n", " | ")[:160] for n in nodes[:6]]
                print(f"  {sel:<34} {len(nodes)} 命中")
                for t in texts:
                    print(f"      · {t}")

        config.LOG_DIR.mkdir(parents=True, exist_ok=True)
        path = config.LOG_DIR / "detail-probe.html"
        path.write_text(page.content(), encoding="utf-8")
        print(f"\n整页快照：{path}")
    finally:
        session.close()
        print("浏览器已关闭")


if __name__ == "__main__":
    main()