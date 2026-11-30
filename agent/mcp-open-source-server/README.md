# 一个独立的开源 MCP 服务端

对应页面：[一个独立的开源 MCP 服务端](https://study.ainiya.de/agent/mcp-open-source-server.html)

把站 07 值班助手里的 jvm-diag 拆成一个独立的 Python 包。`jvm-diag-mcp/` 是一个完整的、可以单独发布的项目（自己的 pyproject.toml，不依赖 `agent/` 的 uv 环境）。

| 目录 / 文件 | 是什么 |
|---|---|
| `jvm-diag-mcp/` | 包本体：`build_server(root)` 工厂 + 三个只读工具（`list_files`、`gc_summary`、`thread_dump_summary`），README、LICENSE、CHANGELOG、server.json 齐全 |
| `jvm-diag-mcp/tests/` | 7 个测试：解析函数吃真实 JDK 17 输出；服务端用 `Client(mcp)` 在内存里连，钉住工具清单、必填参数、只读注解和越界路径 |
| `fixtures-gen/GcStorm.java` | 造 GC 日志：模拟按月导出一次读 412,883 行，做 3 轮 |
| `fixtures-gen/LockPileup.java` | 造线程 dump：导出线程拿着锁睡觉，8 个请求线程排队 |

## 怎么跑

```bash
cd agent/mcp-open-source-server/jvm-diag-mcp
uv sync
uv run pytest -q
uv build                                                   # dist/ 下出 wheel 和 sdist
uvx --from dist/jvm_diag_mcp-0.1.0-py3-none-any.whl jvm-diag-mcp --version

# 接进 Claude Code（只连一下，不调模型、不花额度）
claude mcp add -s local jvm-diag -- uvx --from $PWD/dist/jvm_diag_mcp-0.1.0-py3-none-any.whl jvm-diag-mcp --root $PWD/tests/fixtures
claude mcp get jvm-diag        # Status: ✔ Connected
claude mcp remove -s local jvm-diag
```

重新造测试数据（JDK 17）：

```bash
cd agent/mcp-open-source-server/fixtures-gen
java -Xmx96m -XX:+UseG1GC -Xlog:gc:file=gc.log:time,level,tags GcStorm.java
java LockPileup.java &  sleep 4;  jcmd $! Thread.print > threads.txt;  kill $!
```

## 预期输出

2026-11-30，2 vCPU ARM，uv 0.13.10，Python 3.13.18，mcp 2.3.0，OpenJDK 17.0.21：

```
7 passed in 0.68s
jvm_diag_mcp-0.1.0-py3-none-any.whl 11 KB，sdist 8.6 KB；METADATA 里有 <!-- mcp-name: io.github.archeu/jvm-diag-mcp -->
uvx 空缓存第一次 3.7 秒（装 mcp 和约 28 个依赖，缓存 47 MB），第二次 0.9 秒；系统 Python 3.10 也能跑（2.5 秒）
claude mcp get jvm-diag → ✔ Connected
gc_summary → 停顿 32 次，合计 134 ms，最长 20 ms；Full GC 2 次；最后一次 Full GC 后堆里还剩 47%
thread_dump_summary → 线程 34 个，BLOCKED 8；锁被 export-worker-1 拿着，停在 LockPileup.sleep(LockPileup.java:19)
```

server.json 用 `https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json` 校验通过。没有真的发到 PyPI 和 MCP Registry（要账号）。

## 练习

先猜结果，再运行。

1. 钉版本：README 里两处配置改成 `uvx jvm-diag-mcp@0.1.0`，加一段“怎么升级”。
2. 补一道大小测试：临时目录里造一个 70 MB 的假日志，`gc_summary` 应该返回“超过 64 MB 上限”。
3. 去掉 `-Xlog` 的 `time` 装饰器重跑 GcStorm，`gc_summary(since="20:06")` 应该告诉你缺什么参数。
4. 加第四个工具 `heap_histo_summary`（解析 `jcmd <pid> GC.class_histogram`），升到 0.2.0；想想钉住工具清单的那个测试为什么应该失败。
