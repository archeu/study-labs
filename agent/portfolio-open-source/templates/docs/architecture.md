# 架构

两张图，按 C4 模型的前两层画：先看值班助手和外面的谁打交道，再看它里面有哪些容器。每个部件对应一个设计取舍，见 `docs/adr/`。

## 1. 系统上下文

```mermaid
flowchart LR
  AM[Alertmanager] -- 告警 webhook --> OA[值班助手]
  OA -- 审批卡片 --> ONC[值班工程师]
  ONC -- 批准 / 拒绝 --> OA
  OA -- 读日志、GC、线程 dump --> SVC[被诊断的 Java 服务]
  OA -- messages --> LLM[大模型 API]
  OA -- 建工单 --> TK[工单系统]
```

## 2. 容器

```mermaid
flowchart TB
  IN[告警入口 FastAPI] --> GW[AI 网关：鉴权 配额 护栏]
  GW --> Q[任务队列 + 状态存储]
  Q --> TR[分诊小模型 Qwen3-0.6B / Ollama]
  TR --> OR[主 agent 编排 LangGraph]
  OR --> CX[上下文组装：压缩 记忆]
  CX --> MC[模型客户端：重试 降级 缓存]
  MC -- tool_use --> MCP[jvm-diag-mcp 等 MCP 工具]
  MCP --> KB[知识库检索]
  MCP -- tool_result --> CX
  OR --> AP[审批节点：检查点 + 幂等写]
  AP --> RP[复盘报告]
  RP --> OB[观测与评测：trace 成本 回归]
```

| 部件 | 一句话 | 取舍 |
|---|---|---|
| 分诊小模型 | 每条告警先判类型和级别 | ADR 0001 |
| MCP 工具层 | jvm-diag 是独立开源的包 | ADR 0002 |
| 审批节点 | 等人之前先落检查点 | ADR 0003 |
