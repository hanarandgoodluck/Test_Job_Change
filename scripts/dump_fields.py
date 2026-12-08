"""打印 positionList[0] 里几个关键字段的真实值（技能/福利/JD/地址）。"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dump_state import extract_state  # noqa: E402

state = extract_state(Path(sys.argv[1]).read_text(encoding="utf-8", errors="ignore"))
it = state["positionList"][0]

for k in ("name", "salary60", "salaryReal", "companyName", "companySize", "industryName",
          "financingStage", "cityDistrict", "workCity", "streetName", "tradingArea",
          "education", "workingExp", "jobSkillTags", "skillLabel", "welfareLabel",
          "positionURL", "jobId", "publishTime", "cardCustomJson"):
    print(f"{k:16s} {json.dumps(it.get(k), ensure_ascii=False)[:160]}")

pos = it["jobDetailData"]["position"]
print("\nposition 键：", list(pos.keys()))
print("\ndesc 键：", list(pos.get("desc", {}).keys()))
print("\nJD 前 200 字：", (pos.get("desc", {}).get("description") or "")[:200])
print("\nworkLocation：", json.dumps(pos.get("workLocation"), ensure_ascii=False)[:300])
print("\nskill 相关：", json.dumps(pos.get("skill") or pos.get("skills"), ensure_ascii=False)[:300])