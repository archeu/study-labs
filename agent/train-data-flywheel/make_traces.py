"""造 4 周的分诊 trace 和反馈（全景场景的数字：4,812 次分诊，👍 1,203，👎 187，其中 141 个写了正确答案）。

真实项目里这两份文件来自 tracing 后端（站 09）和值班网页的反馈按钮（站 10）；这里是仿造的，
所以额外多写一份 gold.jsonl（每条的真实答案），只用来量“标签有多脏”，真实项目里没有它。

python3 train-data-flywheel/make_traces.py      # 纯标准库，1 秒；写到 train-data-flywheel/data/
"""
import json
import random
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "train-when-worth"))
import triage  # noqa: E402

N_CALLS, N_UP, N_DOWN, N_FIX = 4812, 1203, 187, 141
START = datetime(2026, 11, 2)
P_TYPE_OK, P_LEVEL_OK = 0.93, 0.88          # 现在用的大模型（场景假设）
P_SINGLE, P_RECUR = 0.88, 0.10             # 只有 1 条的故障占比；老毛病复发的占比
OUT = Path(__file__).resolve().parent / "data"


def jitter(text: str, rng: random.Random) -> str:
    """同一场告警风暴里的下一条：数字略变（时间、耗时、百分比），句子不变。"""
    def bump(m):
        s = m.group(0)
        if "." in s:
            return f"{max(0.1, float(s) * rng.uniform(0.9, 1.1)):.1f}"
        return str(max(1, int(int(s) * rng.uniform(0.9, 1.1))))
    head, _, logs = text.partition("\n")
    return re.sub(r"\d+\.\d+|\d{3,}", bump, head) + "\n" + re.sub(r"(?<=:)\d\d(?= )", lambda m: f"{rng.randint(0, 59):02d}", logs)


def wrong(value: str, pool: list[str], rng: random.Random) -> str:
    return rng.choice([v for v in pool if v != value])


def main():
    rng = random.Random(1102)
    events = []
    # 一次故障 = 一场告警风暴：大多数只有 1 条，少数刷出几十条几乎一样的
    seen = []
    while len(events) < N_CALLS:
        t0 = START + timedelta(seconds=rng.randint(0, 28 * 86400 - 3600))
        # 10% 的故障是老毛病复发：几天后同一个服务、同一种日志又来一次
        old = [b for b, t in seen if t < t0 - timedelta(days=2)]
        base = rng.choice(old) if old and rng.random() < P_RECUR else triage.make_alert(rng)
        seen.append((base, t0))
        size = 1 if rng.random() < P_SINGLE else min(int(rng.paretovariate(1.3)) + 1, 60)
        for k in range(size):
            if len(events) == N_CALLS:
                break
            text = base["alert"] if k == 0 else jitter(base["alert"], rng)
            events.append({"ts": t0 + timedelta(seconds=40 * k + rng.randint(0, 30)), "alert": text,
                           "type": base["type"], "level": base["level"]})
    events.sort(key=lambda e: e["ts"])

    spans, gold = [], []
    for i, e in enumerate(events):
        eid = f"evt-{i:05d}"
        typ = e["type"] if rng.random() < P_TYPE_OK else wrong(e["type"], triage.TYPES, rng)
        lvl = e["level"] if rng.random() < P_LEVEL_OK else wrong(e["level"], triage.LEVELS, rng)
        version = "oncall-triage@3" if e["ts"] < datetime(2026, 11, 16) else "oncall-triage@4"
        spans.append({"trace_id": f"{rng.getrandbits(64):016x}", "event_id": eid, "name": "triage",
                      "ts": e["ts"].isoformat(timespec="seconds"),
                      "attrs": {"prompt_version": version, "model": "big-model-2026-10", "latency_ms": rng.randint(1400, 3600)},
                      "input": e["alert"], "output": json.dumps({"type": typ, "level": lvl}, ensure_ascii=False)})
        gold.append({"event_id": eid, "type": e["type"], "level": e["level"]})

    # 反馈：👍 大多点在答对的上（也有 2% 手滑点在答错的上）；👎 大多点在答错的上
    ok = [s for s, g in zip(spans, gold) if json.loads(s["output"]) == {"type": g["type"], "level": g["level"]}]
    bad = [s for s, g in zip(spans, gold) if json.loads(s["output"]) != {"type": g["type"], "level": g["level"]}]
    up = rng.sample(ok, N_UP - 24) + rng.sample(bad, 24)
    left_bad = [s for s in bad if s not in up]
    down = rng.sample(left_bad, N_DOWN - 9) + rng.sample([s for s in ok if s not in up], 9)
    gmap = {g["event_id"]: g for g in gold}
    feedback = []
    for s in up:
        feedback.append({"event_id": s["event_id"], "vote": "up", "reason": ""})
    fix_ids = {s["event_id"] for s in rng.sample([d for d in down[:N_DOWN - 9]], N_FIX)}
    for s in down:
        g, out = gmap[s["event_id"]], json.loads(s["output"])
        if s["event_id"] in fix_ids:
            # 改判也会出错：3% 的值班同学自己也改错了
            t = g["type"] if rng.random() > 0.03 else wrong(g["type"], triage.TYPES, rng)
            reason = f"应该是 {t}，{g['level']}" if out["type"] != g["type"] else f"级别应该是 {g['level']}"
        else:
            reason = rng.choice(["不对", "分错了", "这个不是这样的", ""])
        feedback.append({"event_id": s["event_id"], "vote": "down", "reason": reason})
    rng.shuffle(feedback)

    OUT.mkdir(exist_ok=True)
    for name, rows in [("spans", spans), ("feedback", feedback), ("gold", gold)]:
        with open(OUT / f"{name}.jsonl", "w") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    n_wrong = len(bad)
    print(f"span {len(spans)} 条（{spans[0]['ts'][:10]} ~ {spans[-1]['ts'][:10]}），大模型答错 {n_wrong} 条（{100 * n_wrong / len(spans):.1f}%）")
    print(f"反馈 {len(feedback)} 条：👍 {N_UP}，👎 {N_DOWN}，其中写了正确答案的 {N_FIX}")


if __name__ == "__main__":
    main()
