"""从已保存的 HTML 快照里把 __INITIAL_STATE__ 抠出来看结构（不需要浏览器）。"""

import json
import re
import sys
from pathlib import Path


def extract_state(html: str):
    key = "__INITIAL_STATE__="
    i = html.find(key)
    if i < 0:
        return None
    i += len(key)
    depth = 0
    for j in range(i, len(html)):
        ch = html[j]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return json.loads(html[i : j + 1])
    return None


def find_positions(node, path="", depth=0, hits=None):
    hits = hits if hits is not None else []
    if depth > 8:
        return hits
    if isinstance(node, list):
        if node and isinstance(node[0], dict) and {"base", "desc"} <= set(node[0].keys()):
            hits.append((path, node))
        return hits
    if isinstance(node, dict):
        for k, v in node.items():
            find_positions(v, f"{path}.{k}" if path else k, depth + 1, hits)
    return hits


def main() -> int:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "data/logs/probe-zhaopin.html")
    html = path.read_text(encoding="utf-8", errors="ignore")
    state = extract_state(html)
    if state is None:
        print("没抠到 __INITIAL_STATE__")
        return 1
    print("顶层键：", list(state.keys())[:20])
    hits = find_positions(state)
    print(f"岗位数组：{[(p, len(v)) for p, v in hits]}")
    if not hits:
        # 也许结构不同，退回找带 positionName 的对象
        def scan(node, path=""):
            out = []
            if isinstance(node, dict):
                if "positionName" in node:
                    out.append((path, node))
                for k, v in node.items():
                    out += scan(v, f"{path}.{k}")
            elif isinstance(node, list):
                for i, v in enumerate(node[:3]):
                    out += scan(v, f"{path}[{i}]")
            return out

        got = scan(state)
        print(f"positionName 对象：{len(got)}，前两个路径：{[p for p, _ in got[:2]]}")
        if not got:
            return 1
        sample = got[0][1]
    else:
        sample = hits[0][1][0]

    def walk(obj, prefix="", depth=0):
        for k, v in obj.items():
            name = f"{prefix}.{k}" if prefix else k
            if isinstance(v, str):
                print(f"  {name:44s} {v[:80]!r}")
            elif isinstance(v, (int, float, bool)) or v is None:
                print(f"  {name:44s} {v}")
            elif isinstance(v, list):
                print(f"  {name:44s} [list {len(v)}] {json.dumps(v, ensure_ascii=False)[:80]}")
            elif isinstance(v, dict) and depth < 3:
                walk(v, name, depth + 1)

    walk(sample)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())