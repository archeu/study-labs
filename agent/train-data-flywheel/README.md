# 数据飞轮：从线上 trace 和反馈到训练数据

对应页面：[数据飞轮：从线上 trace 和反馈到训练数据](https://study.ainiya.de/agent/train-data-flywheel.html)

把 4 周的分诊 trace 和值班网页上的 👍 / 👎 变成训练数据：接上反馈、定标签、去重、按时间切、查泄漏、写文件。
站 11 后面的 LoRA、GRPO 两页用这里写出的 `data/train.jsonl`、`data/test.jsonl`。

## 怎么跑

纯标准库，不用装依赖：

```bash
cd agent
python3 train-data-flywheel/make_traces.py      # 仿造 4,812 条 span + 1,390 条反馈（+ 只有仿造数据才有的 gold.jsonl）
python3 train-data-flywheel/build_dataset.py    # 写出 data/train.jsonl、val.jsonl、test.jsonl、pairs.jsonl、split_combos.json
```

告警文本由 `../train-when-worth/triage.py` 生成，全是仿照真实现场写的假数据。`data/` 不进仓库。

## 预期输出

2026-11-30，Python 3.10（标准库），不到 1 秒：

```
1 接反馈：4812 条 span，扔掉 46 条（👎 没给答案），剩 4766 条
   改判    141 条，标签错的   1.4%
   👍    1203 条，标签错的   2.0%
   沉默   3422 条，标签错的  20.7%   ← 没人点 👎 不等于答对了
2 告警指纹 2766 个，最大的一场风暴 61 条
  不去重、随机切 9:1：留出集里 56% 的告警，训练集里有同指纹的
3 按时间切（2026-11-23 起做留出），各自去重：训练侧 2162 条，留出侧 786 条
  留出侧里 23% 的指纹在训练侧出现过（复发的老毛病、跨过切分点的风暴）
  把它们从留出侧去掉：剩 604 条，泄漏 0%
4 训练 2000（改判 104、👍 629、沉默 1267，标签错的 14.6%），验证 130，留出 200
  偏好对（改判前 vs 改判后）128 对
```

## 练习

先猜结果，再运行。

1. 在 `build_dataset.py` 里只保留“改判”和“👍”两种来源的样本。训练集还剩多少条？标签错的比例降到多少？
2. 把 `make_traces.py` 的 `P_RECUR` 调到 0.3（老毛病复发更多），按时间切以后的泄漏会变成多少？
3. 给 `fingerprint()` 再加一条规则：把服务名的编号也换成 `#`（`order-04` → `order-#`）。指纹数会少多少？留出集还剩几条？这样是更严还是过严？
