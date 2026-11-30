"""留出集 200 条：同一份模型输出，分别对着“反馈标签”和“复核过的标签”打分。

uv run python train-lora/eval_holdout.py                                   # 底座，训练前
uv run python train-lora/eval_holdout.py train-lora/data/r16-n320/adapter  # 挂上 LoRA

留出集是按时间切出来的，标签和训练集一样来自线上反馈：七成是“沉默”，本身就有错。
拿它当考卷，模型答对了也会被判错。考卷要用复核过的标签；仿造数据里，复核过的标签就是
make_traces.py 写的 gold.jsonl（真实项目里是人工或大模型复核的那一份）。
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FLY = HERE.parent / "train-data-flywheel" / "data"
sys.path.insert(0, str(HERE.parent / "train-when-worth"))
import triage  # noqa: E402


def load_holdout(reviewed: bool = True) -> list[dict]:
    """reviewed=True：类型和级别换成复核过的标签；False：原样用反馈标签。"""
    rows = [json.loads(x) for x in open(FLY / "test.jsonl")]
    if not reviewed:
        return rows
    gold = {g["event_id"]: g for g in map(json.loads, open(FLY / "gold.jsonl"))}
    return [{**r, "type": gold[r["event_id"]]["type"], "level": gold[r["event_id"]]["level"]} for r in rows]


def rate(outs: list[str], data: list[dict]) -> dict:
    sc = [triage.score(o, d) for o, d in zip(outs, data)]
    return {k: round(100 * sum(s[k] for s in sc) / len(sc)) for k in ("json", "type", "level", "both")}


def main():
    from peft import PeftModel
    adapter = sys.argv[1] if len(sys.argv) > 1 else None
    model, tok = triage.load("Qwen/Qwen3-0.6B")
    if adapter:
        model = PeftModel.from_pretrained(model, adapter)
    model.eval()
    fb, rv = load_holdout(False), load_holdout(True)
    noisy = sum((a["type"], a["level"]) != (b["type"], b["level"]) for a, b in zip(fb, rv))
    outs, st = triage.predict(model, tok, [triage.messages(triage.RULES, d["alert"]) for d in rv], batch=16)
    name = Path(adapter).parent.name if adapter else "base"
    out_dir = HERE / "data"
    out_dir.mkdir(exist_ok=True)
    with open(out_dir / f"holdout-{name}.jsonl", "w") as f:
        for d, o in zip(rv, outs):
            f.write(json.dumps({"event_id": d["event_id"], "out": o}, ensure_ascii=False) + "\n")
    a, b = rate(outs, fb), rate(outs, rv)
    print(f"[{name}] 留出集 200 条（反馈标签里有 {noisy} 条和复核的不一样），{st['sec_per_item']:.2f}s/条")
    for label, r in (("对着反馈标签", a), ("对着复核标签", b)):
        print(f"  {label}：JSON {r['json']}%  类型 {r['type']}%  级别 {r['level']}%  都对 {r['both']}%")
    runs = HERE / "runs"
    runs.mkdir(exist_ok=True)
    (runs / f"holdout-{name}.json").write_text(json.dumps({"adapter": adapter, "noisy_labels": noisy, "feedback": a,
                                                            "reviewed": b, "sec_per_item": round(st["sec_per_item"], 2)},
                                                           ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
