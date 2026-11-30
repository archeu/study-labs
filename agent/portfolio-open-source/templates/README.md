# 值班助手

一个替值班工程师查线上故障的 agent：告警进来，它自己分诊、查日志和 GC、翻运维手册，要动手时先问人，恢复后写复盘。

```text
# make demo 的输出节选（把这里换成你录下的真实输出）
[20:16:00] 告警 OrderApiP99High  order-04 P99 2.1s  → 事件 alert-7f3a
[20:16:01] 分诊（本地 Qwen3-0.6B）：type=GC level=P1
[20:17:40] 根因：20:00 上线的按月导出一次读 412,883 行，Full GC 3 次 × 约 1.9 秒
[20:17:40] 等待审批：建工单 / 发通知 / 导出接口限流到 0
[21:03:10] 复盘报告已写入 reports/alert-7f3a.md（8 条结论，每条带引用）
```

## 快速开始

需要 Docker 和 uv。`make demo` 默认走回放模式：模型的响应是录好的，**不需要任何 API key**，也不花钱。

```bash
git clone https://github.com/<你>/oncall-assistant && cd oncall-assistant
cp .env.example .env
make demo
```

想接真模型：在 `.env` 里填 `ANTHROPIC_API_KEY`，再 `make demo MODE=live`。

## 它是怎么搭的

12 个部件，从告警入口到复盘报告：见 [docs/architecture.md](docs/architecture.md)。

## 它有多好

50 条评测用例、7 次运行，结果和 95% 区间见 [EVAL_REPORT.md](EVAL_REPORT.md)。一句话：评测流程可以一条命令复现；本机小模型的绝对通过率很低，报告里写了为什么。

## 为什么这样设计

- [0001 分诊用自训的小模型，不用大模型](docs/adr/0001-small-model-triage.md)
- [0002 JVM 诊断工具做成本地 stdio 包，不做远程服务](docs/adr/0002-local-stdio-mcp.md)
- [0003 审批节点先落检查点，再等人](docs/adr/0003-checkpoint-before-approval.md)

## 它不做什么

- 不自动执行写操作：建工单、发通知、限流都要人批准。
- 不读 `--root` 以外的文件，不连生产 JVM。
- 评测用例是仿照真实值班问题写的假现场，不含任何公司的真实数据。

## License

MIT
