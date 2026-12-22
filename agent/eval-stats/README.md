# 够用的统计：样本量和置信区间

对应页面：[够用的统计：样本量和置信区间](https://study.ainiya.de/agent/eval-stats.html)

| 文件 | 是什么 |
|---|---|
| `stats.py` | 几个统计量，只用标准库：Wilson 区间、翻面的精确 p（双侧 / 只问变坏）、bootstrap 差值区间、要多少条用例、0/n 的上限 |
| `main.py` | 用在站 09 真跑过的几次评测上（读 `../eval-dataset/runs/`，每次 50 条），再把公式验算一遍 |

## 怎么跑

不装任何包，Python 3.10 以上就行，不用联网，也不用模型。

```bash
cd agent
python3 eval-stats/main.py single                              # 每次评测的通过率和区间
python3 eval-stats/main.py pair base-@3-r1 pr57-@4-r1          # PR #57：两版逐条配对
python3 eval-stats/main.py pair base-@3-r1 base-@3-r2          # 同一版自己和自己比
python3 eval-stats/main.py size                                # 要多少条才看得出
python3 eval-stats/main.py check                               # 验算，约 15 秒
```

## 预期输出

2 核 ARM，Python 3.10。随机的部分都固定了种子，重跑结果一样。

```
PR #57（@4 对 @3）：看过现场 0/12，p = 0.0005，真变好；没怪错 11/3，双侧 p = 0.0574、只问变坏 0.0287，在边上；其余分不出
同一版两遍：五个指标都分不出；但输出 token 平均多 51 个，95% 区间 +22.5 ~ +80.9，不含 0（两次运行的环境不一样，原因没有查出来）
样本量：翻面 20% 时，看出 10 个点要 155 条，5 个点要 625 条
验算：真实通过率 4%、50 条时，课本公式的“95% 区间”只有 86.7% 盖得住，Wilson 是 95.1%
```

Wilson 区间、精确 p、bootstrap 和 0/n 的上限，跟 statsmodels 0.15.0、scipy 1.18.1 的结果对过，一致。

## 练习

先猜结果，再运行。

1. 在 `eval-ci-gate/gate.py` 每条配对规则后面打印 `p_worse(b, c)`，用 `base-@3-r1` 和 `pr57-@4-r1` 跑：“没怪错”应是 2.9%，“看过现场”应是 100%。
2. 用自己的评测集，同一版跑两遍，数翻面的比例，代进 `cases_needed`，说出“我这套题只看得出多少个点以上的变化”。
3. `pair base-@3-r1 tuned-@6-qwen17-r1`：先猜哪几项是真的，再看输出，写成四行结论。
