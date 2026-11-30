# 跟进新东西的方法：先上地图，再决定学不学

对应页面：[跟进新东西的方法：先上地图，再决定学不学](https://study.ainiya.de/agent/follow-new-tech.html)

| 文件 | 是什么 |
|---|---|
| `cadence.py` | 读 PyPI 公开 JSON，统计这门课用到的 9 个包最近 90 天各发了多少个版本 |
| `radar.json` | 个人技术雷达：每条写落在全景哪一站（0 = 地图外）、替换 / 增强 / 新增、档位、证据、复查日期。8 条都来自前 11 站本机实测撞上的变化 |
| `radar.py` | 按档位列出、按站数热度、列出到期该复查的；缺站号、档位或复查日期直接报错 |

只用标准库，系统 python3 就能跑。

## 怎么跑

```bash
python3 agent/follow-new-tech/cadence.py
python3 agent/follow-new-tech/radar.py               # 按今天算
python3 agent/follow-new-tech/radar.py 2027-02-01    # 假装到了某一天，看哪些到期
```

## 预期输出

2026-12-01，Python 3.10：

```
cadence：fastapi 54、anthropic 31、langchain-core 26、transformers 14、langgraph 13、trl 12、pydantic 7、vllm 6、mcp 3，合计 166 个版本
radar：采用 4、试用 2、评估 1、暂缓 1；按站：分诊小模型 3、MCP 工具层 2、模型客户端 1、主 agent 编排 1、地图外 1；到期该复查：没有
radar 2027-02-01：到期 3 条（vLLM ARM CPU 镜像、MCP Registry、多模态与 computer use）
```

PyPI 的数字每天都在变，你跑出来的会不一样。

## 练习

1. 这周看到的一个新东西，按落点、证据、代价写进 `radar.json`。
2. `radar.py 2027-01-01`，给 MCP Registry 那条试用下结论。
3. 加一道检查：证据里只有“文章”“测评”、没有“实测”“发行说明”的，不许进采用档。
