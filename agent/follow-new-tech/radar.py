"""个人技术雷达：每条新东西先落到全景的某一站，再定档位和复查日期。

    python3 agent/follow-new-tech/radar.py            # 按档位列出、按站数热度、列出到期该复查的
    python3 agent/follow-new-tech/radar.py 2027-02-01 # 假装今天是这一天，看哪些到期

条目在 radar.json 里手写。只用标准库。
"""

import collections
import datetime as dt
import json
import sys
from pathlib import Path

RINGS = ["采用", "试用", "评估", "暂缓"]
MEANING = {"采用": "主线已经在用", "试用": "在一个小地方真用，限期看结果", "评估": "限时读一手资料 + 小实验，再定", "暂缓": "现在不碰，写下为什么"}
STOPS = {0: "地图外", 1: "告警入口", 2: "AI 网关", 3: "任务队列", 4: "分诊小模型", 5: "主 agent 编排", 6: "上下文组装",
         7: "模型客户端", 8: "MCP 工具层", 9: "知识库检索", 10: "先问人", 11: "复盘报告", 12: "观测与评测"}


def main() -> None:
    today = sys.argv[1] if len(sys.argv) > 1 else dt.date.today().isoformat()
    items = json.loads((Path(__file__).parent / "radar.json").read_text(encoding="utf-8"))
    bad = [i["name"] for i in items if i["ring"] not in RINGS or i["stop"] not in STOPS or not i.get("review_by")]
    if bad:
        sys.exit("这几条缺档位、站号或复查日期：" + "；".join(bad))
    print(f"雷达（{len(items)} 条，今天按 {today} 算）")
    for ring in RINGS:
        rows = [i for i in items if i["ring"] == ring]
        print(f"\n{ring}（{MEANING[ring]}）：{len(rows)} 条")
        for i in rows:
            print(f"  [{i['stop']:>2} {STOPS[i['stop']]}] {i['kind']}  {i['name']}\n      证据：{i['evidence']}  复查：{i['review_by']}")
    heat = collections.Counter(STOPS[i["stop"]] for i in items)
    print("\n按站：" + "、".join(f"{k} {v}" for k, v in heat.most_common()))
    due = [i for i in items if i["review_by"] <= today]
    print("到期该复查：" + ("；".join(f"{i['name']}（{i['ring']}，{i['review_by']}）" for i in due) if due else "没有"))


if __name__ == "__main__":
    main()
