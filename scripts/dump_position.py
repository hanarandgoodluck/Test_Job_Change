"""把 __INITIAL_STATE__ 里 positionList[0] 的结构摊平打印，摸清字段名。

    python scripts/dump_position.py data/logs/probe-zhaopin.html
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dump_state import extract_state  # noqa: E402


def walk(obj, prefix="", depth=0, max_depth=3):
    for k, v in obj.items():
        name = f"{prefix}.{k}" if prefix else k
        if isinstance(v, str):
            print(f"  {name:52s} {v[:70]!r}")
        elif isinstance(v, (int, float, bool)) or v is None:
            print(f"  {name:52s} {v}")
        elif isinstance(v, list):
            head = json.dumps(v[:2], ensure_ascii=False)[:90] if v else "[]"
            print(f"  {name:52s} [list {len(v)}] {head}")
        elif isinstance(v, dict) and depth < max_depth:
            walk(v, name, depth + 1, max_depth)
        else:
            print(f"  {name:52s} {{obj}} {list(v.keys())[:8] if isinstance(v, dict) else type(v)}")


def main() -> int:
    path = Path(sys.argv[1])
    state = extract_state(path.read_text(encoding="utf-8", errors="ignore"))
    items = state["positionList"]
    print(f"positionList len={len(items)}")
    print("\n=== positionList[0] 顶层键 ===")
    print(list(items[0].keys()))
    print("\n=== 展开 ===")
    walk(items[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())