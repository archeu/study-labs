"""GRPO：在 LoRA SFT 之后的 Qwen3-0.6B 上，用奖励那页的 strict() 做一次强化学习。

前置：数据飞轮那页写出 data/train.jsonl；LoRA 那页训出 train-lora/data/<TAG>/adapter
uv run python train-grpo/grpo_triage.py            # 2 核 CPU：默认 30 步，见 README 的耗时

环境变量：SFT_TAG（从哪个 LoRA 接着训）、STEPS、G（每题几个答案）、LR、BETA、SKIP（跳过训练集前多少条，避开 SFT 用过的）
"""
import json
import os
import sys
import time
from pathlib import Path

import torch
from datasets import Dataset
from peft import PeftModel
from trl import GRPOConfig, GRPOTrainer

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "train-when-worth"))
sys.path.insert(0, str(HERE.parent / "train-reward"))
import triage  # noqa: E402
from reward import for_trl, strict  # noqa: E402
sys.path.insert(0, str(HERE.parent / "train-lora"))
from eval_holdout import load_holdout  # noqa: E402

MODEL = os.environ.get("MODEL", "Qwen/Qwen3-0.6B")
SFT_TAG = os.environ.get("SFT_TAG", "r16-n320")
STEPS = int(os.environ.get("STEPS", "30"))
G = int(os.environ.get("G", "8"))
LR = float(os.environ.get("LR", "2e-5"))
BETA = float(os.environ.get("BETA", "0.0"))
SKIP = int(os.environ.get("SKIP", "400"))
OUT = HERE / "data" / f"grpo-from-{SFT_TAG}"


def evaluate(model, tok, data, label):
    model.eval()
    outs, st = triage.predict(model, tok, [triage.messages(triage.RULES, d["alert"]) for d in data], batch=16)
    sc = [triage.score(o, d) for o, d in zip(outs, data)]
    rw = sum(strict(o, d["type"], d["level"]) for o, d in zip(outs, data)) / len(data)
    row = {**{k: round(100 * sum(s[k] for s in sc) / len(sc)) for k in ("json", "type", "level", "both")}, "reward": round(rw, 3)}
    print(f"[{label}] {len(data)} 条  JSON {row['json']}%  类型 {row['type']}%  级别 {row['level']}%  都对 {row['both']}%  "
          f"平均奖励 {row['reward']}  {st['sec_per_item']:.2f}s/条", flush=True)
    return row


def main():
    t0 = time.time()
    base, tok = triage.load(MODEL)
    model = PeftModel.from_pretrained(base, str(HERE.parent / "train-lora" / "data" / SFT_TAG / "adapter"), is_trainable=True)
    eval48 = triage.eval_set()
    # GRPO 前的分数就是 LoRA 那页训完的分数（同一份 LoRA、贪心解码），EVAL_BEFORE=0 时跳过，省 4 分钟
    before = evaluate(model, tok, eval48, "GRPO 前（SFT 之后）· 48 条") if os.environ.get("EVAL_BEFORE", "1") == "1" else None

    # 奖励拿标准答案打分，标准答案错了奖励就错：GRPO 只用标签干净的两种来源（改判、👍），并避开 SFT 用过的前 SKIP 条
    rows = [json.loads(x) for x in open(HERE.parent / "train-data-flywheel" / "data" / "train.jsonl")][SKIP:]
    rows = [r for r in rows if r["src"] in ("改判", "👍")][:STEPS * 8 // G]
    prompts = [tok.apply_chat_template(triage.messages(triage.RULES, r["alert"]), add_generation_prompt=True,
                                       tokenize=False, enable_thinking=False) for r in rows]
    ds = Dataset.from_list([{"prompt": p, "gold_type": r["type"], "gold_level": r["level"]} for p, r in zip(prompts, rows)])

    args = GRPOConfig(output_dir=str(OUT), max_steps=STEPS, per_device_train_batch_size=8, gradient_accumulation_steps=1,
                      num_generations=G, max_completion_length=24, temperature=1.0, learning_rate=LR, beta=BETA,
                      logging_steps=1, save_strategy="no", report_to=[], use_cpu=True, seed=42,
                      log_completions=False, bf16=False)   # 同 LoRA 那页：CPU 上关掉 TRL 默认的 bf16
    tok.padding_side = "left"
    trainer = GRPOTrainer(model=model, reward_funcs=for_trl(strict), args=args, train_dataset=ds, processing_class=tok)
    t1 = time.time()
    trainer.train()
    train_min = (time.time() - t1) / 60
    hist = [{k: round(h[k], 4) for k in ("reward", "reward_std", "frac_reward_zero_std", "loss") if k in h} | {"step": h["step"]}
            for h in trainer.state.log_history if "reward" in h]
    print(f"GRPO {trainer.state.global_step} 步，{train_min:.1f} 分钟", flush=True)
    for h in hist:
        print("  ", h, flush=True)

    after = evaluate(trainer.model, tok, eval48, "GRPO 后 · 48 条")
    test = load_holdout()                      # 复核过的标签，和 LoRA 那页同一张考卷
    after_test = evaluate(trainer.model, tok, test, "GRPO 后 · 200 条留出集")
    trainer.model.save_pretrained(OUT / "adapter")
    (HERE / "runs").mkdir(exist_ok=True)
    (HERE / "runs" / f"grpo-from-{SFT_TAG}.json").write_text(json.dumps(
        {"sft_tag": SFT_TAG, "steps": STEPS, "G": G, "lr": LR, "beta": BETA, "n_prompts": len(ds), "train_min": round(train_min, 1),
         "before48": before, "after48": after, "after_test200": after_test, "history": hist,
         "total_min": round((time.time() - t0) / 60, 1)}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
