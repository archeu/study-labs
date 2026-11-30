# 后训练全景：SFT、DPO、RLHF、GRPO 各解决什么

对应页面：[后训练全景：SFT、DPO、RLHF、GRPO 各解决什么](https://study.ainiya.de/agent/train-overview.html)

同一条分诊告警（站 03 的 order-04 Full GC），在 SFT、DPO、GRPO 里各变成什么训练信号。只算信号，不更新参数。

## 怎么跑

```bash
cd agent && uv sync --group train          # PyTorch 走 CPU 源，见 pyproject.toml
uv run python train-overview/signals.py    # 第一次会从 Hugging Face 下载 Qwen/Qwen3-0.6B（约 1.5 GB）
```

- 换模型：`MODEL=Qwen/Qwen3-1.7B uv run python train-overview/signals.py`
- 换随机种子（GRPO 那一组 8 个答案会变）：`SEED=1 uv run ...`

## 预期输出

2026-11-30，2 核 ARM（无 GPU）、Python 3.13、torch 2.15.0+cpu、transformers 5.24.1，约 72 秒：

```
[不训] 贪心解码：{"type": "order-04", "level": "P1"}   奖励 0.4
[SFT] ... 'GC'  p=0.000  -log p=14.53  <- 最意外
   SFT loss = 平均 -log p = 1.054（整句 log p = -14.76）
[DPO] 训练开始：策略 = 参考模型
   β×(Δ好 - Δ坏) = +0.00   loss = -log σ(...) = 0.693
   参考模型此刻：log p(好)=-14.76，log p(坏)=-9.57，它还更偏向坏答案
[GRPO] 一组 8 个答案（温度 1.0），组平均 0.29，标准差 0.16
   #1 奖励 0.4  优势 +0.72  调高  {"type": "order-*", "level": "P1"}
   #3 奖励 0.1  优势 -1.21  调低  {"type": "下单或支付链路……
```

三点：没训的 0.6B 把服务名当成类型；SFT 的 loss 几乎全在 “GC” 这一个 token 上；GRPO 这一组没有一个答案类型对，优势全由级别决定，所以要先 SFT。

## 练习

先猜结果，再运行。

1. 在 `SYSTEM` 里加一句“type 是故障类型，不是服务名”，“GC” 那个 token 的 -log p 会降到多少？贪心解码会变对吗？
2. 把 `reward()` 改成只看 JSON 能不能解析（能解析就 1 分）。8 个答案的优势会是多少？
3. 把 `REJECTED` 换成 `{"type": "GC", "level": "P2"}`（只错级别），参考模型下 log p(好) 和 log p(坏) 的差会变大还是变小？
