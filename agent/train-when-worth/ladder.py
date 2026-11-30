"""提示词能把 0.6B 的分诊推到多高：同一份 48 条评测集，四级提示词各跑一遍。

uv run python train-when-worth/ladder.py              # 2 核 CPU 上约 10 分钟
MODEL=Qwen/Qwen3-1.7B uv run python train-when-worth/ladder.py
"""
import collections
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import triage  # noqa: E402

MODEL = os.environ.get("MODEL", "Qwen/Qwen3-0.6B")
RUNGS = [
    ("① 只说要 JSON", triage.BARE, 0),
    ("② 写清类型和级别规则", triage.RULES, 0),
    ("③ 规则 + 提醒 + 4 个例子", triage.RULES_PLUS, 1),
    ("④ 规则 + 提醒 + 8 个例子", triage.RULES_PLUS, 2),
]


def main():
    data = triage.eval_set()
    model, tok = triage.load(MODEL)
    results = []
    for name, system, k in RUNGS:
        ex = triage.shots(k) if k else []
        convs = [triage.messages(system, d["alert"], ex) for d in data]
        outs, st = triage.predict(model, tok, convs)
        sc = [triage.score(o, d) for o, d in zip(outs, data)]
        wrong = collections.Counter((triage.parse(o) or {}).get("type", "非 JSON") for o, s in zip(outs, sc) if not s["type"])
        row = {"rung": name, "shots": len(ex), "prompt_tokens": round(st["prompt_tokens"]),
               "sec_per_item": round(st["sec_per_item"], 2),
               **{k2: round(100 * sum(s[k2] for s in sc) / len(sc)) for k2 in ("json", "type", "level", "both")},
               "wrong_type_top": wrong.most_common(4)}
        results.append(row)
        print(f"{name:<16} 提示 {row['prompt_tokens']:>5} token  JSON {row['json']:>3}%  类型 {row['type']:>3}%  "
              f"级别 {row['level']:>3}%  都对 {row['both']:>3}%  {row['sec_per_item']:.2f}s/条  错的类型填了：{row['wrong_type_top']}",
              flush=True)
    out = Path(__file__).resolve().parent / "runs"
    out.mkdir(exist_ok=True)
    tag = MODEL.split("/")[-1]
    (out / f"ladder-{tag}.json").write_text(json.dumps({"model": MODEL, "n": len(data), "date": time.strftime("%Y-%m-%d"),
                                                        "results": results}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
