# LoRA 微调一个开源小模型

对应页面：[LoRA 微调一个开源小模型](https://study.ainiya.de/agent/train-lora.html)

用 peft 的 LoRA + TRL 的 `SFTTrainer`，把 Qwen3-0.6B 训成分诊专用：告警进来，回一行 `{"type": …, "level": …}`。
训练数据是数据飞轮那页的 `train.jsonl`，考试用同一页按时间切出来的 200 条留出集（标签换成复核过的）和第 ② 站那 48 条固定评测集。

| 文件 | 做什么 |
|---|---|
| `sft_lora.py` | 挂 LoRA（r=16、α=32、all-linear）→ SFT → 存 LoRA → 两份评测，结果写 `runs/sft-<TAG>.json` |
| `eval_holdout.py` | 200 条留出集，同一份输出分别对着反馈标签和复核标签打分；不带参数评底座，带 LoRA 路径评训练后 |

## 怎么跑

```bash
cd agent
uv sync --group train                                   # torch（CPU 版）、transformers、peft、trl、datasets
python3 train-data-flywheel/make_traces.py && python3 train-data-flywheel/build_dataset.py
uv run python train-lora/sft_lora.py                    # 默认 320 条、1 轮；EVAL_BEFORE=0 跳过训练前评测
uv run python train-lora/eval_holdout.py                # 底座在留出集上的分数
uv run python train-lora/eval_holdout.py train-lora/data/r16-n320/adapter
```

模型第一次运行时从 Hugging Face 下载（1.5 GB）。环境变量：`N_TRAIN`、`EPOCHS`、`LR`、`RANK`、`ALPHA`、`TAG`。

**CPU 上必须 `bf16=False`**：TRL 1.19 默认 `bf16=True`，没有 bf16 指令的 CPU（这台 ARM Neoverse N1）会退回很慢的路径，40 分钟走不完 5 步。

## 预期输出

2026-11-30，2 核 ARM（Neoverse N1）、无 GPU，Python 3.13，torch 2.15 CPU、transformers 5.24、peft 0.22、trl 1.19，fp32：

```
训练样本 320 条，平均 235 token；标签来源 {'改判': 10, '👍': 100, '沉默': 210}
LoRA r=16：可训练 10,092,544 / 606,142,464 个参数（1.67%）
训练 40 步，94.1 分钟；loss [(5, 0.3923), (10, 0.1379), (15, 0.1366), (20, 0.1308), (25, 0.119), (30, 0.1347), (35, 0.1184), (40, 0.1014)]
[训练后 · 48 条固定评测集] 48 条  JSON 100%  类型 100%  级别 46%  都对 46%  5.07s/条
LoRA 文件 40.4 MB

$ uv run python train-lora/eval_holdout.py
[base] 留出集 200 条（反馈标签里有 32 条和复核的不一样），4.50s/条
  对着反馈标签：JSON 99%  类型 18%  级别 29%  都对 4%
  对着复核标签：JSON 99%  类型 19%  级别 28%  都对 4%
$ uv run python train-lora/eval_holdout.py train-lora/data/r16-n320/adapter
[r16-n320] 留出集 200 条（反馈标签里有 32 条和复核的不一样），4.52s/条
  对着反馈标签：JSON 100%  类型 91%  级别 56%  都对 50%
  对着复核标签：JSON 100%  类型 100%  级别 58%  都对 58%
```

读法：类型学会了（19% → 100%），级别没学会（28% → 58%，要查表比大小）；同一份输出对着反馈标签只有 91%，扣的分是考卷的错。
`runs/` 里是这次的完整结果。

## 练习

先猜结果，再运行。

1. 只用干净的标签：在 `sft_lora.py` 里只取来源是改判和 👍 的样本，同样 320 条，再训一次。类型已经 100%，级别会不会跟着涨？
2. 换 rank：`RANK=4` 和 `RANK=64` 各训一次，比较可训练参数、LoRA 文件大小、训练时间和准确率。
3. 故意右侧补齐：评测前把 `padding_side` 留在 `"right"`，看输出变成什么样。
