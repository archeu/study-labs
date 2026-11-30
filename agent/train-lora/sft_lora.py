"""LoRA 微调 Qwen3-0.6B 做分诊：数据来自数据飞轮那页，评测用第 ② 站那 48 条固定评测集。

uv sync --group train
python3 train-data-flywheel/make_traces.py && python3 train-data-flywheel/build_dataset.py
uv run python train-lora/sft_lora.py                # 2 核 CPU：默认 320 条、1 轮，见 README 的耗时

环境变量：N_TRAIN（条数）、EPOCHS、LR、RANK、ALPHA、MODEL、TAG（输出目录名）
"""
import json
import os
import sys
import time
from pathlib import Path

import torch
from datasets import Dataset
from peft import LoraConfig
from trl import SFTConfig, SFTTrainer

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "train-when-worth"))
import triage  # noqa: E402
from eval_holdout import load_holdout  # noqa: E402  留出集用复核过的标签打分

MODEL = os.environ.get("MODEL", "Qwen/Qwen3-0.6B")
N_TRAIN = int(os.environ.get("N_TRAIN", "320"))
EPOCHS = float(os.environ.get("EPOCHS", "1"))
LR = float(os.environ.get("LR", "2e-4"))
RANK = int(os.environ.get("RANK", "16"))
ALPHA = int(os.environ.get("ALPHA", str(2 * RANK)))
TAG = os.environ.get("TAG", f"r{RANK}-n{N_TRAIN}")
OUT = HERE / "data" / TAG
SYSTEM = triage.RULES            # 级别阈值会变，留在提示词里；要训进去的是“看日志认类型”


def prompt_text(tok, alert: str) -> str:
    """训练和推理用同一个函数渲染提示词：同一个模板、同样关掉思考（后训练全景那页的坑 2）。"""
    return tok.apply_chat_template(triage.messages(SYSTEM, alert), add_generation_prompt=True,
                                   tokenize=False, enable_thinking=False)


def evaluate(model, tok, data, label):
    model.eval()
    outs, st = triage.predict(model, tok, [triage.messages(SYSTEM, d["alert"]) for d in data], batch=16)
    sc = [triage.score(o, d) for o, d in zip(outs, data)]
    row = {k: round(100 * sum(s[k] for s in sc) / len(sc)) for k in ("json", "type", "level", "both")}
    print(f"[{label}] {len(data)} 条  JSON {row['json']}%  类型 {row['type']}%  级别 {row['level']}%  都对 {row['both']}%  "
          f"{st['sec_per_item']:.2f}s/条", flush=True)
    return row, outs


def main():
    t0 = time.time()
    model, tok = triage.load(MODEL)
    test = load_holdout()                      # 200 条按时间切的留出集，标签换成复核过的（反馈标签有错）
    before_test = evaluate(model, tok, test, "训练前 · 200 条按时间切的留出集")[0] if os.environ.get("EVAL_BEFORE", "1") == "1" else None
    rows = [json.loads(x) for x in open(HERE.parent / "train-data-flywheel" / "data" / "train.jsonl")][:N_TRAIN]
    ds = Dataset.from_list([{"prompt": prompt_text(tok, r["alert"]), "completion": triage.answer(r)} for r in rows])
    n_tok = sum(len(tok(r["prompt"] + r["completion"]).input_ids) for r in ds)
    print(f"训练样本 {len(ds)} 条，平均 {n_tok / len(ds):.0f} token；标签来源 "
          f"{ {s: sum(r['src'] == s for r in rows) for s in ('改判', '👍', '沉默')} }", flush=True)

    lora = LoraConfig(r=RANK, lora_alpha=ALPHA, lora_dropout=0.05, target_modules="all-linear", task_type="CAUSAL_LM")
    args = SFTConfig(output_dir=str(OUT), num_train_epochs=EPOCHS, per_device_train_batch_size=4,
                     gradient_accumulation_steps=2, learning_rate=LR, lr_scheduler_type="cosine", warmup_steps=3,
                     logging_steps=5, save_strategy="no", report_to=[], max_length=512, use_cpu=True,
                     dataloader_num_workers=0, seed=42,
                     bf16=False)          # TRL 默认 bf16=True；这台 CPU 没有 bf16 指令，矩阵乘法会退回很慢的路径
    tok.padding_side = "right"                 # 训练时右侧补齐；推理时 triage.predict 会改回左侧
    trainer = SFTTrainer(model=model, args=args, train_dataset=ds, processing_class=tok, peft_config=lora)
    trainable, total = trainer.model.get_nb_trainable_parameters()
    print(f"LoRA r={RANK}：可训练 {trainable:,} / {total:,} 个参数（{100 * trainable / total:.2f}%）", flush=True)
    t1 = time.time()
    trainer.train()
    train_sec = time.time() - t1
    losses = [(h["step"], round(h["loss"], 4)) for h in trainer.state.log_history if "loss" in h]
    print(f"训练 {trainer.state.global_step} 步，{train_sec / 60:.1f} 分钟；loss {losses}", flush=True)

    tok.padding_side = "left"
    trainer.model.save_pretrained(OUT / "adapter")
    size = sum(f.stat().st_size for f in (OUT / "adapter").rglob("*") if f.is_file())
    after, outs = evaluate(trainer.model, tok, triage.eval_set(), "训练后 · 48 条固定评测集")
    after_test, _ = evaluate(trainer.model, tok, test, "训练后 · 200 条按时间切的留出集")
    report = {"model": MODEL, "n_train": len(ds), "epochs": EPOCHS, "lr": LR, "rank": RANK, "alpha": ALPHA,
              "trainable": trainable, "total": total, "steps": trainer.state.global_step, "train_min": round(train_sec / 60, 1),
              "loss": losses, "adapter_bytes": size, "eval48": after, "test200_before": before_test, "test200": after_test,
              "samples": [{"alert": d["alert"][:60], "gold": triage.answer(d), "out": o} for d, o in zip(triage.eval_set()[:6], outs[:6])],
              "total_min": round((time.time() - t0) / 60, 1)}
    (HERE / "runs").mkdir(exist_ok=True)
    (HERE / "runs" / f"sft-{TAG}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    print(f"LoRA 文件 {size / 1e6:.1f} MB，全程 {report['total_min']} 分钟", flush=True)


if __name__ == "__main__":
    main()
