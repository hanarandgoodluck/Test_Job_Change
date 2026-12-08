"""探活第二步：把页面里的首屏 JSON（SSR 数据）挖出来看结构。

三个平台都是 SPA，但首屏往往已经把搜索结果的完整数据塞进了 window 上的
某个全局变量（智联是 __INITIAL_STATE__）。能拿到这份 JSON 就不必逐条开详情页，
请求量能压掉一个数量级 —— 这条路径值得先确认。

    python scripts/probe_json.py zhaopin --keyword python --city 重庆
    python scripts/probe_json.py job51 --keyword python

输出：JSON 顶层键、找到的岗位数组路径、单条记录里非空字段（字符串截断）。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config  # noqa: E402
from app.collectors.base import TrackQuery  # noqa: E402
from app.collectors.browser import SessionHandle  # noqa: E402
from app.collectors.registry import get_adapter  # noqa: E402

# 常见的首屏数据挂载点
GLOBALS = ["__INITIAL_STATE__", "__NUXT__", "__NEXT_DATA__", "__DATA__", "pageData"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("platform")
    ap.add_argument("--keyword", default="python")
    ap.add_argument("--city", default="重庆")
    args = ap.parse_args()

    adapter = get_adapter(args.platform)
    handle = SessionHandle(config.BROWSER_DIR)

    try:
        page = handle.session.page
        page.goto(adapter.search_url(TrackQuery(keyword=args.keyword, city=args.city)), wait_until="domcontentloaded")
        page.wait_for_timeout(3000)
        print(f"url : {page.url}")

        found = page.evaluate(
            """
            (names) => {
              const out = {};
              for (const n of names) {
                const v = window[n];
                if (v && typeof v === 'object') out[n] = v;
              }
              return {hits: Object.keys(out), sizes: Object.fromEntries(Object.keys(out).map(k => [k, JSON.stringify(out[k]).length]))};
            }
            """,
            GLOBALS,
        )
        print(f"globals: {found}")

        if not found.get("hits"):
            print("没有找到首屏 JSON，只能走 DOM")
            return 0

        dump = page.evaluate(
            """
            (names) => {
              // 递归找「像岗位列表」的数组：元素是对象，且带 title/name/salary 之类的键
              const KEY_HINT = /(position|job|list|result|data)/i;
              const JOB_HINT = /(salary|title|name|jobName|positionName)/;
              const paths = [];
              const visit = (node, path, depth) => {
                if (!node || depth > 7) return;
                if (Array.isArray(node)) {
                  if (node.length >= 3 && node[0] && typeof node[0] === 'object') {
                    const keys = Object.keys(node[0]);
                    if (keys.some((k) => JOB_HINT.test(k))) {
                      paths.push({path, len: node.length, keys: keys.slice(0, 24)});
                    }
                  }
                  return;
                }
                if (typeof node !== 'object') return;
                for (const k of Object.keys(node)) {
                  if (KEY_HINT.test(k) || depth < 3) visit(node[k], path ? path + '.' + k : k, depth + 1);
                }
              };
              for (const n of names) {
                if (window[n]) visit(window[n], n, 0);
              }
              return paths.slice(0, 8);
            }
            """,
            found["hits"],
        )
        print("\n候选岗位数组：")
        for p in dump:
            print(f"  {p['path']}  len={p['len']}  keys={p['keys']}")

        if not dump:
            return 0

        first_path = dump[0]["path"]
        sample = page.evaluate(
            """
            (path) => {
              const walk = (p) => p.split('.').reduce((o, k) => (o == null ? o : o[k]), window);
              const arr = walk(path);
              const one = arr && arr[0];
              if (!one) return null;
              const flat = {};
              const push = (v, k) => {
                if (v == null || v === '') return;
                if (typeof v === 'string') flat[k] = v.length > 90 ? v.slice(0, 90) + '…' : v;
                else if (typeof v === 'number' || typeof v === 'boolean') flat[k] = v;
                else if (Array.isArray(v)) flat[k] = '[array ' + v.length + '] ' + JSON.stringify(v).slice(0, 70);
                else if (typeof v === 'object') flat[k] = '{obj} ' + Object.keys(v).slice(0, 10).join(',');
              };
              for (const [k, v] of Object.entries(one)) push(v, k);
              // 再下钻一层，很多平台把字段藏在 base/desc/company 里
              for (const [k, v] of Object.entries(one)) {
                if (v && typeof v === 'object' && !Array.isArray(v)) {
                  for (const [k2, v2] of Object.entries(v)) push(v2, k + '.' + k2);
                }
              }
              return flat;
            }
            """,
            first_path,
        )
        print(f"\n{first_path}[0] 字段：")
        for k, v in (sample or {}).items():
            print(f"  {k:34s} {v}")

        out = config.LOG_DIR / f"json-{adapter.name}.json"
        config.LOG_DIR.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"paths": dump, "sample": sample}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n保存：{out}")
    finally:
        handle.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())