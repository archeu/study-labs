"""同一条分诊告警，在 SFT / DPO / GRPO 里各变成什么训练信号。只算信号，不更新参数。

uv sync --group train
uv run python train-overview/signals.py            # 默认 Qwen/Qwen3-0.6B，CPU 上约 1 分钟
"""
import json
import math
import os
import re
import time

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL = os.environ.get("MODEL", "Qwen/Qwen3-0.6B")
torch.manual_seed(int(os.environ.get("SEED", "7")))

SYSTEM = (
    "你是值班助手的告警分诊器。只输出一行 JSON：{\"type\": 类型, \"level\": 级别}。\n"
    "类型只能是 GC、数据库、支付、前端 之一。\n"
    "级别：下单或支付链路（order-*、pay-*）上，错误率 ≥ 5% 或 P99 ≥ 2s 为 P1；"
    "只影响后台和报表（admin-*、report-*）为 P3；其余为 P2。"
)
ALERT = (
    "告警：order-04 接口 P99 2.1s（阈值 800ms），持续 3 分钟。\n"
    "日志：\n"
    "20:12:43 [GC (Allocation Failure)] Full GC 1873ms, heap 3.9G->3.7G\n"
    "20:12:45 WARN OrderController: request timeout after 2000ms\n"
    "20:12:51 [GC (Allocation Failure)] Full GC 1802ms, heap 3.9G->3.8G"
)
GOLD = {"type": "GC", "level": "P1"}
CHOSEN = json.dumps(GOLD, ensure_ascii=False)                                   # 改判后（对）
REJECTED = json.dumps({"type": "数据库", "level": "P2"}, ensure_ascii=False)    # 改判前（错）


def reward(text: str) -> float:
    """够用的规则奖励（奖励那一页会细讲）：不是 JSON 得 0；是 JSON 得 0.1，类型对 +0.6，级别对 +0.3。"""
    m = re.search(r"\{.*?\}", text, re.S)
    try:
        obj = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        obj = None
    if not isinstance(obj, dict):
        return 0.0
    return 0.1 + 0.6 * (obj.get("type") == GOLD["type"]) + 0.3 * (obj.get("level") == GOLD["level"])


def main():
    t0 = time.time()
    tok = AutoTokenizer.from_pretrained(MODEL)
    model = AutoModelForCausalLM.from_pretrained(MODEL, dtype=torch.float32).eval()
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": ALERT}]
    prompt = tok.apply_chat_template(msgs, add_generation_prompt=True, tokenize=False, enable_thinking=False)
    p_ids = tok(prompt, return_tensors="pt").input_ids
    print(f"模型 {MODEL}，提示词 {p_ids.shape[1]} 个 token，加载 {time.time() - t0:.1f}s")

    def answer_logprobs(answer: str):
        """答案每个 token 在模型下的 log 概率。训练时调的就是这些数。"""
        a_ids = tok(answer + "<|im_end|>", return_tensors="pt", add_special_tokens=False).input_ids
        ids = torch.cat([p_ids, a_ids], dim=1)
        with torch.no_grad():
            logits = model(ids).logits[0, p_ids.shape[1] - 1:-1]
        lp = torch.log_softmax(logits.float(), dim=-1).gather(1, a_ids[0][:, None])[:, 0]
        return [tok.decode([t]) for t in a_ids[0]], lp

    # 0. 不训，模型自己怎么答
    with torch.no_grad():
        out = model.generate(p_ids, attention_mask=torch.ones_like(p_ids), max_new_tokens=40, do_sample=False)
    greedy = tok.decode(out[0, p_ids.shape[1]:], skip_special_tokens=True).strip()
    print(f"\n[不训] 贪心解码：{greedy}   奖励 {reward(greedy):.1f}")

    # 1. SFT：只看标准答案，每个 token 的 -log p 求平均就是 loss
    toks, lp = answer_logprobs(CHOSEN)
    print(f"\n[SFT] 标准答案 {CHOSEN}")
    for t, v in zip(toks, lp.tolist()):
        flag = "  <- 最意外" if v == lp.min().item() else ""
        print(f"   {t!r:>12}  p={math.exp(v):.3f}  -log p={max(0.0, -v):.2f}{flag}")
    print(f"   SFT loss = 平均 -log p = {-lp.mean().item():.3f}（整句 log p = {lp.sum().item():.2f}）")

    # 2. DPO：一好一坏，看的是“比参考模型多偏好好答案多少”
    lp_c = lp.sum().item()
    lp_r = answer_logprobs(REJECTED)[1].sum().item()
    beta = 0.1
    print()
    for name, dc, dr in [("训练开始：策略 = 参考模型", 0.0, 0.0),
                         ("假设训了几步：好答案 +2，坏答案 -3", 2.0, -3.0),
                         ("假设两个都被压低：好 -1，坏 -6", -1.0, -6.0)]:
        margin = beta * ((dc) - (dr))
        loss = -math.log(1 / (1 + math.exp(-margin)))
        print(f"[DPO] {name}")
        print(f"   β×(Δ好 - Δ坏) = {margin:+.2f}   loss = -log σ(...) = {loss:.3f}")
    print(f"   参考模型此刻：log p(好)={lp_c:.2f}，log p(坏)={lp_r:.2f}，"
          f"它{'已经' if lp_c > lp_r else '还'}更偏向{'好' if lp_c > lp_r else '坏'}答案")

    # 3. GRPO：同一条告警采 8 个答案，按规则打分，组内标准化成优势
    g = 8
    with torch.no_grad():
        batch = p_ids.repeat(g, 1)
        outs = model.generate(batch, attention_mask=torch.ones_like(batch), max_new_tokens=40, do_sample=True, temperature=1.0, top_p=1.0)
    texts = [tok.decode(o[p_ids.shape[1]:], skip_special_tokens=True).strip() for o in outs]
    r = torch.tensor([reward(t) for t in texts])
    std = r.std()                                   # 无偏标准差，和 TRL 的 nanstd 一样
    adv = (r - r.mean()) / (std + 1e-4)
    print(f"\n[GRPO] 一组 {g} 个答案（温度 1.0），组平均 {r.mean():.2f}，标准差 {std:.2f}")
    for i, (t, ri, ai) in enumerate(zip(texts, r.tolist(), adv.tolist()), 1):
        short = t.replace("\n", " ")[:46]
        print(f"   #{i} 奖励 {ri:.1f}  优势 {ai:+.2f}  {'调高' if ai > 0.01 else ('调低' if ai < -0.01 else '不动')}  {short}")
    print(f"\n总耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
