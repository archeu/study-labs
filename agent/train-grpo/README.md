# 用 GRPO 在分诊任务上做一次强化学习

对应页面：[用 GRPO 在分诊任务上做一次强化学习](https://study.ainiya.de/agent/train-grpo.html)

从 LoRA 那页训出来的 LoRA 出发，用 TRL 的 `GRPOTrainer` 做一次 GRPO：每道题采 8 个答案，用奖励那页的 `strict()` 打分。
题目是 `train.jsonl` 第 400 条以后、来源为改判或 👍 的告警（标签干净，也避开 SFT 用过的样本）。

## 怎么跑

```bash
cd agent
uv sync --group train
python3 train-data-flywheel/make_traces.py && python3 train-data-flywheel/build_dataset.py
uv run python train-lora/sft_lora.py                          # 先有 SFT 的 LoRA：train-lora/data/r16-n320/adapter
EVAL_BEFORE=0 uv run python train-grpo/grpo_triage.py         # 30 步；GRPO 前的分数就是 SFT 训完的分数
```

环境变量：`SFT_TAG`（从哪份 LoRA 接着训）、`STEPS`、`G`（每题几个答案）、`LR`、`BETA`、`SKIP`、`EVAL_BEFORE`。
CPU 上 `bf16=False` 已经写在脚本里（TRL 默认开 bf16，没有 bf16 指令的 CPU 会慢到走不动）。

## 预期输出

2026-11-30，2 核 ARM（Neoverse N1）、无 GPU，Python 3.13，torch 2.15 CPU、transformers 5.24、peft 0.22、trl 1.19，fp32：

```
GRPO 30 步，86.6 分钟
   {'reward': 0.5125, 'reward_std': 0.3182, 'frac_reward_zero_std': 0.0, 'loss': -0.0, 'step': 1}
   ...
   {'reward': 0.7, 'reward_std': 0.0, 'frac_reward_zero_std': 0.0, 'loss': -0.0006, 'step': 15}   # 8 个全是 0.7，白算
   ...
[GRPO 后 · 48 条] 48 条  JSON 100%  类型 98%  级别 46%  都对 46%  平均奖励 0.825  4.80s/条
[GRPO 后 · 200 条留出集] 200 条  JSON 100%  类型 98%  级别 58%  都对 57%  平均奖励 0.866  4.65s/条
```

和 SFT 之后比（200 条留出集，复核标签）：类型 100% → 98%，级别 58% → 58%，平均奖励 0.872 → 0.866。
30 道题、每步一道，这一次没有练出提升；门禁上 SFT 版本胜出，部署那页用 SFT 的 LoRA。每步完整日志在 `runs/grpo-from-r16-n320.json`。

第 15、28 步 8 个答案全是 0.7 分，`frac_reward_zero_std` 却记成 0：float32 求平均的舍入让标准差变成 6.4e-8，
TRL 用 `torch.isclose`（默认绝对容差 1e-8）判断是不是 0。看 `reward_std < 1e-6` 更可靠。

## 练习

先猜结果，再运行。

1. 把温度降到 0.3，`STEPS=5` 跑一次。`frac_reward_zero_std` 和 `reward_std` 会怎么变？
2. 奖励只看类型（级别交给代码算）：SFT 之后类型已经 100%，这一回 GRPO 还有东西可学吗？先猜 `frac_reward_zero_std`。
3. 先试采再挑题：用 SFT 的 LoRA 在 100 道候选题上每题采 8 个，只留有对有错的题，再跑 30 步，和本页的结果比。
