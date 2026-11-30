# 什么时候值得训模型，什么时候改提示词就够

对应页面：[什么时候值得训模型，什么时候改提示词就够](https://study.ainiya.de/agent/train-when-worth.html)

- `triage.py`：站 11 共用的分诊工具：假告警生成（四类根因、三档级别，标准答案由规则算出）、48 条固定评测集、提示词（BARE / RULES / RULES_PLUS + 例子）、判分、批量贪心推理。后面几页都 `import triage`。
- `ladder.py`：同一份评测集、同一个模型，四级提示词各跑一遍。
- `enum_rung.py`：在第 ③ 级的提示词上，把 type / level 约束到枚举值（贪心约束解码）。

## 怎么跑

```bash
cd agent && uv sync --group train
python3 train-when-worth/triage.py                   # 看 4 条样例告警，纯标准库
uv run python train-when-worth/ladder.py              # 2 核 CPU 约 45 分钟
uv run python train-when-worth/enum_rung.py           # 约 15 分钟
```

结果写在 `runs/ladder-<模型>.json`、`runs/enum-<模型>.json`。

## 预期输出

2026-11-30，2 核 ARM（无 GPU）、Python 3.13、torch 2.15 CPU、Qwen3-0.6B，48 条，贪心：

```
① 只说要 JSON       提示   160 token  JSON 100%  类型  17%  级别   0%  都对   0%  3.45s/条
② 写清类型和级别规则      提示   223 token  JSON 100%  类型  23%  级别  31%  都对   2%  4.87s/条
③ 规则 + 提醒 + 4 个例子 提示   817 token  JSON 100%  类型  65%  级别  35%  都对  27%  16.83s/条
④ 规则 + 提醒 + 8 个例子 提示  1326 token  JSON 100%  类型  83%  级别  42%  都对  42%  31.20s/条
⑤ ③ + 约束到枚举      提示   817 token  JSON 100%  类型  65%  级别  35%  都对  27%  18.76s/条
```

例子最管用，但每一级提示都更长；级别靠提示词上不去；约束解码一个点都没加（错的全是认错根因，不是写出了枚举外的值）。

## 练习

先猜结果，再运行。

1. 只让模型出 `type`，级别用 `triage.level_of()` 由代码算，再统计“都对”。会接近类型那一列，还是级别那一列？
2. `MODEL=Qwen/Qwen3-1.7B uv run python train-when-worth/ladder.py`（要下载约 3.4 GB）：换大一号的模型，这一级台阶值多少分？
3. 在页面 ④ 的实验台里，单价 ¥0.03、GPU ¥3,000、维护 ¥2,000 时，每天多少次调用开始回本？
