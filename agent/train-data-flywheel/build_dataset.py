"""把 trace 和反馈变成训练数据：接上反馈、定标签、去重、按时间切、查泄漏、写文件。

python3 train-data-flywheel/make_traces.py
python3 train-data-flywheel/build_dataset.py     # 纯标准库，1 秒；结果写到 train-data-flywheel/data/
"""
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "train-when-worth"))
import triage  # noqa: E402

DATA = Path(__file__).resolve().parent / "data"
TEST_FROM = "2026-11-23"          # 最后一周做留出集
N_TRAIN, N_VAL, N_TEST = 2000, 130, 200


def read(name):
    return [json.loads(x) for x in open(DATA / f"{name}.jsonl")]


def fingerprint(alert: str) -> str:
    """告警指纹：去掉时间和所有数字，只留句子的样子。同一场风暴的几十条会落到同一个指纹上。"""
    s = re.sub(r"\d\d:\d\d:\d\d ", "", alert)
    return re.sub(r"\d+(\.\d+)?", "#", s)


def correction(reason: str, out: dict):
    """从 👎 的理由里读出改判：'应该是 数据库，P1' 或 '级别应该是 P2'。读不出返回 None。"""
    t = next((x for x in triage.TYPES if x in reason), None)
    lv = re.search(r"P[123]", reason)
    if not t and not lv:
        return None
    return {"type": t or out["type"], "level": lv.group(0) if lv else out["level"]}


def noise(rows, gold):
    if not rows:
        return 0.0
    return 100 * sum({"type": r["type"], "level": r["level"]} != {"type": gold[r["event_id"]]["type"], "level": gold[r["event_id"]]["level"]}
                     for r in rows) / len(rows)


def leak(train, test):
    fp = {r["fp"] for r in train}
    return 100 * sum(r["fp"] in fp for r in test) / max(1, len(test))


def main():
    spans, fb = read("spans"), {f["event_id"]: f for f in read("feedback")}
    gold = {g["event_id"]: g for g in read("gold")}          # 只有仿造数据才有，用来量标签噪声

    # 1. 接上反馈，定标签
    rows, dropped = [], 0
    for s in spans:
        out, f = json.loads(s["output"]), fb.get(s["event_id"])
        if f and f["vote"] == "down":
            fix = correction(f["reason"], out)
            if fix is None:
                dropped += 1                                   # 说了不对，没说对的是什么：扔掉
                continue
            label, src = fix, "改判"
        elif f and f["vote"] == "up":
            label, src = out, "👍"
        else:
            label, src = out, "沉默"
        rows.append({"trace_id": s["trace_id"], "event_id": s["event_id"], "ts": s["ts"], "alert": s["input"],
                     "type": label["type"], "level": label["level"], "src": src,
                     "prompt_version": s["attrs"]["prompt_version"], "fp": fingerprint(s["input"]),
                     "rejected": out if src == "改判" else None})
    by_src = defaultdict(list)
    for r in rows:
        by_src[r["src"]].append(r)
    print(f"1 接反馈：{len(spans)} 条 span，扔掉 {dropped} 条（👎 没给答案），剩 {len(rows)} 条")
    for k in ("改判", "👍", "沉默"):
        print(f"   {k:<3} {len(by_src[k]):>5} 条，标签错的 {noise(by_src[k], gold):5.1f}%")

    # 2. 两种切法比泄漏。先看最常见的错法：不去重、随机切 9:1
    rng = random.Random(3)
    shuffled = rows[:]
    rng.shuffle(shuffled)
    cut = int(len(shuffled) * 0.9)
    sizes = Counter(r["fp"] for r in rows)
    print(f"2 告警指纹 {len(sizes)} 个，最大的一场风暴 {max(sizes.values())} 条")
    print(f"  不去重、随机切 9:1：留出集里 {leak(shuffled[:cut], shuffled[cut:]):.0f}% 的告警，训练集里有同指纹的")

    # 3. 正确的顺序：先按时间切，再各自去重，最后查两边的指纹有没有重叠
    prio = {"改判": 0, "👍": 1, "沉默": 2}

    def dedupe(items):
        best = {}
        for r in sorted(items, key=lambda r: (prio[r["src"]], r["ts"])):
            best.setdefault(r["fp"], r)               # 同一个指纹只留一条：改判 > 👍 > 沉默，同级留最早的
        return sorted(best.values(), key=lambda r: r["ts"])
    early = dedupe([r for r in rows if r["ts"] < TEST_FROM])
    late = dedupe([r for r in rows if r["ts"] >= TEST_FROM])
    print(f"3 按时间切（{TEST_FROM} 起做留出），各自去重：训练侧 {len(early)} 条，留出侧 {len(late)} 条")
    print(f"  留出侧里 {leak(early, late):.0f}% 的指纹在训练侧出现过（复发的老毛病、跨过切分点的风暴）")
    late = [r for r in late if r["fp"] not in {e["fp"] for e in early}]
    print(f"  把它们从留出侧去掉：剩 {len(late)} 条，泄漏 {leak(early, late):.0f}%")
    uniq = early + late

    # 3'. 四种做法的对照表（页面实验台用的就是这几行数字）
    combos = {}
    for dd in (False, True):
        for how in ("random", "time", "time+fp"):
            if how == "random":
                pool = dedupe(rows) if dd else rows[:]
                random.Random(3).shuffle(pool)
                a, b = pool[:int(len(pool) * 0.9)], pool[int(len(pool) * 0.9):]
            else:
                a = [r for r in rows if r["ts"] < TEST_FROM]
                b = [r for r in rows if r["ts"] >= TEST_FROM]
                if dd:
                    a, b = dedupe(a), dedupe(b)
                if how == "time+fp":
                    fa = {r["fp"] for r in a}
                    b = [r for r in b if r["fp"] not in fa]
            combos[f"{how}|{'dedupe' if dd else 'raw'}"] = {"train": len(a), "test": len(b), "leak": round(leak(a, b)),
                                                            "noise": round(noise(a, gold), 1)}
    (DATA / "split_combos.json").write_text(json.dumps(combos, ensure_ascii=False, indent=1))
    for k, v in combos.items():
        print(f"   {k:<16} 训练侧 {v['train']:>5}  留出侧 {v['test']:>4}  泄漏 {v['leak']:>3}%  训练侧标签错 {v['noise']}%")

    # 4. 抽样成三份
    rng.shuffle(early)
    val, train = early[:N_VAL], early[N_VAL:N_VAL + N_TRAIN]
    test = sorted(rng.sample(late, min(N_TEST, len(late))), key=lambda r: r["ts"])
    mix = Counter(r["src"] for r in train)
    print(f"4 训练 {len(train)}（改判 {mix['改判']}、👍 {mix['👍']}、沉默 {mix['沉默']}，标签错的 {noise(train, gold):.1f}%），"
          f"验证 {len(val)}，留出 {len(test)}（另加第 ② 站那 48 条固定评测集）")
    pairs = [r for r in uniq if r["src"] == "改判" and r["rejected"] != {"type": r["type"], "level": r["level"]}]
    print(f"  偏好对（改判前 vs 改判后）{len(pairs)} 对")

    def dump(name, items):
        with open(DATA / f"{name}.jsonl", "w") as f:
            for r in items:
                f.write(json.dumps({k: v for k, v in r.items() if k not in ("rejected", "fp")}, ensure_ascii=False) + "\n")
    dump("train", train)
    dump("val", val)
    dump("test", test)
    with open(DATA / "pairs.jsonl", "w") as f:
        for r in pairs:
            f.write(json.dumps({"trace_id": r["trace_id"], "alert": r["alert"], "chosen": {"type": r["type"], "level": r["level"]},
                                "rejected": r["rejected"]}, ensure_ascii=False) + "\n")
    print(f"5 写出 {DATA.name}/train.jsonl、val.jsonl、test.jsonl、pairs.jsonl；每条都带 trace_id")


if __name__ == "__main__":
    main()
