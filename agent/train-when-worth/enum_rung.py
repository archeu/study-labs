"""第 ⑤ 级：在第 ③ 级的提示词上，再把 type / level 约束到枚举值里（约束解码的做法）。

格式错误被堵死以后，还剩多少错？剩下的就是“看错了根因”，提示词和格式约束都管不到。
做法和 JSON Schema 的 enum 约束一样：每一步只允许“还能拼成某个合法值”的 token，从里面挑概率最大的。

uv run python train-when-worth/enum_rung.py           # 2 核 CPU 上约 3 分钟
"""
import json
import os
import sys
import time
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import triage  # noqa: E402

MODEL = os.environ.get("MODEL", "Qwen/Qwen3-0.6B")


def pick(model, tok, ids, past, cands):
    """贪心约束解码：从候选里逐 token 挑，直到只剩一个候选。返回 (候选, 新的 past, 最后的 logits)。"""
    seqs = {c: tok(c, add_special_tokens=False).input_ids for c in cands}
    out = model(ids, past_key_values=past, use_cache=True)
    past, logits, chosen, i = out.past_key_values, out.logits[0, -1], [], 0
    alive = dict(seqs)
    while True:
        allowed = {s[i] for s in alive.values() if len(s) > i}
        nxt = max(allowed, key=lambda t: logits[t].item())
        chosen.append(nxt)
        alive = {c: s for c, s in alive.items() if len(s) > i and s[i] == nxt}
        i += 1
        done = [c for c, s in alive.items() if len(s) == i]
        if len(alive) == 1 or done:
            name = done[0] if done else next(iter(alive))
            rest = seqs[name][i:]                         # 只剩一个候选时，剩下的 token 是强制的
            feed = torch.tensor([chosen[-1:] + rest])
            out = model(feed, past_key_values=past, use_cache=True)
            return name, out.past_key_values
        out = model(torch.tensor([[nxt]]), past_key_values=past, use_cache=True)
        past, logits = out.past_key_values, out.logits[0, -1]


def main():
    data = triage.eval_set()
    model, tok = triage.load(MODEL)
    ex = triage.shots(1)
    t0, hit = time.time(), {"type": 0, "level": 0, "both": 0}
    with torch.no_grad():
        for d in data:
            prompt = tok.apply_chat_template(triage.messages(triage.RULES_PLUS, d["alert"], ex),
                                             add_generation_prompt=True, tokenize=False, enable_thinking=False)
            ids = tok(prompt + '{"type": "', return_tensors="pt").input_ids
            typ, past = pick(model, tok, ids, None, triage.TYPES)
            mid = tok('", "level": "', add_special_tokens=False, return_tensors="pt").input_ids
            lvl, _ = pick(model, tok, mid, past, triage.LEVELS)
            hit["type"] += typ == d["type"]
            hit["level"] += lvl == d["level"]
            hit["both"] += typ == d["type"] and lvl == d["level"]
    n = len(data)
    row = {"rung": "⑤ ③ + 约束到枚举", **{k: round(100 * v / n) for k, v in hit.items()}, "json": 100,
           "sec_per_item": round((time.time() - t0) / n, 2)}
    print(f"{row['rung']}  JSON 100%  类型 {row['type']}%  级别 {row['level']}%  都对 {row['both']}%  {row['sec_per_item']}s/条")
    out = Path(__file__).resolve().parent / "runs"
    out.mkdir(exist_ok=True)
    (out / f"enum-{MODEL.split('/')[-1]}.json").write_text(json.dumps(row, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
