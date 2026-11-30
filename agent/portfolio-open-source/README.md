# 作品集：值班助手全部开源，附架构文档和评测报告

对应页面：[作品集：值班助手全部开源，附架构文档和评测报告](https://study.ainiya.de/agent/portfolio-open-source.html)

三个工具 + 一套模板，都只用 Python 标准库，系统自带的 python3（3.10）就能跑，不用 `uv sync`。

| 文件 | 是什么 |
|---|---|
| `portfolio_check.py` | 开源前体检：快速开始、许可证、锁文件、一条命令、不用 key、架构、ADR、评测报告、CI、大文件、git 历史里的密钥（只报位置，不打印密钥） |
| `eval_report.py` | 读站 09 的 `eval-dataset/runs/*/scores.json`，生成带 95% Wilson 区间和差值区间的 `EVAL_REPORT.md`；不重跑模型 |
| `EVAL_REPORT.md` | 上面脚本的输出（7 次运行） |
| `replay.py` | 录制回放：按规范化后的请求算指纹；自带演示：system 带时间戳时，不规范化回放命中 0/5，规范化后 5/5 |
| `templates/` | 值班助手独立仓库的骨架：README、Makefile、.env.example、C4 架构文档、3 篇 ADR、CI、评测报告 |

## 怎么跑

```bash
cd agent
python3 portfolio-open-source/portfolio_check.py ..                     # 体检整个 study-labs
python3 portfolio-open-source/portfolio_check.py portfolio-open-source/templates
python3 portfolio-open-source/eval_report.py > portfolio-open-source/EVAL_REPORT.md
python3 portfolio-open-source/replay.py
```

## 预期输出

2026-11-30，2 vCPU ARM，Python 3.10：

```
体检 study-labs：2/11（只过了“没有大文件”“历史里没有密钥”），249 次提交扫描 3.5 秒
体检 templates：9/11（缺 LICENSE 和锁文件，留给拼仓库时补）
评测报告：7 次运行通过 1～7 条（共 50 条）；同一配置两遍 2 → 3，差值 -8～+13 个百分点，分不出；
          0.6B 上 @3 → @6 是 1 → 7，差值 +1～+24，唯一能确定的提升
回放：system 带时间戳=是  指纹去掉易变字段=否  回放命中 0/5；其余三种 5/5
```

## 练习

先猜结果，再运行。

1. 给体检加一项：README 首屏有没有写“它不做什么”。对 templates 应该 ✓，对 study-labs ✗。
2. 回放的占位规则里加上事件键（`alert-xxxx`），让两次运行的事件键不同，确认仍然 5/5。
3. 在评测报告里加“配对比较”一节，复用 `eval-ci-gate/gate.py` 的规则对 @3 → @6 逐条比。
4. 把 templates 填成真的值班助手仓库，体检到 11/11。
