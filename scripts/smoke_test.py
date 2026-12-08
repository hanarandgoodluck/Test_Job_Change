"""M0 冒烟测试：起应用、跑迁移、打接口，不启动服务器。

用法：.venv\\Scripts\\python.exe scripts\\smoke_test.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app  # noqa: E402
from app.db.conn import connect  # noqa: E402


def main() -> int:
    app = create_app()
    client = app.test_client()

    health = client.get("/api/system/health")
    assert health.status_code == 200, health.data
    h = health.get_json()["data"]
    print(f"[health]   status={h['status']}  db_ok={h['db']['ok']}  tables={h['db']['tables']}")
    assert h["db"]["ok"], "数据库不可用"

    overview = client.get("/api/overview")
    assert overview.status_code == 200, overview.data
    o = overview.get_json()["data"]
    print(f"[overview] jobs_total={o['jobs_total']}  platforms={len(o['platforms'])}")
    assert len(o["platforms"]) == 4, "平台数量应为 4"

    missing = client.get("/api/nope")
    print(f"[404]      status={missing.status_code}  body={missing.get_json()}")
    assert missing.status_code == 404

    # 平台 key 必须和采集器注册表一致：写成 zhilian 而任务是 zhaopin，状态会永远查不到
    from app.collectors.registry import platforms as registered
    keys = {p["key"] for p in o["platforms"]}
    registered_keys = set(registered())
    print(f"[platforms] overview={sorted(keys)}  registry={sorted(registered_keys)}")
    assert keys == registered_keys, f"总览页平台 key 与采集器不一致：{keys ^ registered_keys}"

    conn = connect()
    tables = [
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]
    versions = [r[0] for r in conn.execute("SELECT version FROM schema_version ORDER BY version")]
    conn.close()

    print(f"[tables]   {len(tables)} 张：{', '.join(tables)}")
    print(f"[migrate]  {versions}")

    print("\n冒烟测试通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())