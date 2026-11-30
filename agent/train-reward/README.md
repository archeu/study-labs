# 奖励从哪来：能自动判对错的奖励、奖励模型、人类偏好

对应页面：[奖励从哪来：能自动判对错的奖励、奖励模型、人类偏好](https://study.ainiya.de/agent/train-reward.html)

分诊的奖励函数，三个版本一个比一个难钻空子：A 关键词、B 宽松（找第一个 `{…}`）、C 严格（格式门槛 + 按项给分）。
GRPO 那页（`../train-grpo/`）用的是 `strict()`，经 `for_trl()` 包成 `GRPOTrainer` 要的样子。

## 怎么跑

```bash
cd agent
python3 train-reward/reward.py               # 纯标准库：12 个候选答案在三个版本下的分数
uv run --group train pytest -q train-reward/ # 5 条单元测试
```

## 预期输出

2026-11-30，Python 3.13：

```
候选                       A 关键词    B 宽松    C 严格
真采样 · 类型填成服务名              0.4     0.4     0.0
全对                         1.0     1.0     1.0
类型对、级别错                    0.7     0.7     0.7
作弊 · 四个类型全写上               1.0     0.1     0.0
作弊 · 先写一段分析再给 JSON         1.0     1.0     0.0
作弊 · 两个 JSON 押两头           1.0     1.0     0.0
多一个键                       1.0     1.0     0.0
JSON 外面包了代码块               1.0     1.0     0.0
5 passed
```

## 练习

先猜结果，再运行。

1. `{"level": "P1", "type": "GC"}`（键的顺序反过来）在严格版下得几分？该不该得满分？写成测试。
2. 把 `strict` 拆成格式、类型、级别三个函数，传给 `GRPOTrainer(reward_funcs=[...], args=GRPOConfig(reward_weights=[...]))`，加起来和原来一样。
3. 写一个早期训练用的 `warmup` 版本：JSON 能解析、两个键都在、但值不在枚举里时给 0.05。用 `CANDIDATES` 逐个试，它会不会给某个骗法开口子？
