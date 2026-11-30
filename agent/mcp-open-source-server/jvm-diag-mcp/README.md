# jvm-diag-mcp

只读的 JVM 诊断 MCP 服务端：把 GC 日志和线程 dump 读成几行摘要，给 Claude Code、IDE 或你自己的 agent 用。

<!-- mcp-name: io.github.archeu/jvm-diag-mcp -->

```text
gc_summary("order-svc-gc.log")
→ 全程：停顿 32 次，合计 134 ms，最长 20 ms（GC(31) Pause Full (G1 Compaction Pause)）。
  Full GC 2 次，最近 2 次：23:37 94M->39M(96M) 18 ms；23:37 94M->45M(96M) 20 ms。
  最后一次 Full GC 后堆里还剩 47%：活着的对象多（大批量查询、缓存、泄漏），加堆只能推迟，不能根治。
  To-space exhausted 2 次：年轻代复制时老年代放不下，常在 Full GC 之前出现。
```

## 三个工具（都只读）

| 工具 | 参数 | 做什么 |
|---|---|---|
| `list_files` | `pattern`（默认 `*`） | 列出 `--root` 下能读的文件 |
| `gc_summary` | `file`，`since`（HH:MM，可选） | 解析 `-Xlog:gc` 日志：停顿次数、最长停顿、Full GC、回收后堆占用 |
| `thread_dump_summary` | `file` | 解析 `jcmd <pid> Thread.print` / `jstack`：各状态线程数、谁拿着锁、谁在排队、有没有死锁 |

它只读 `--root` 指定的目录，路径越界直接拒绝；不执行任何命令，也不连 JVM；不需要任何 API key。

## 30 秒用上

需要 [uv](https://docs.astral.sh/uv/)（Python 3.10+ 由 uv 自动准备）。

```bash
# Claude Code
claude mcp add jvm-diag -- uvx jvm-diag-mcp --root /var/log/order-svc
```

其他客户端（Claude Desktop、Cursor 等）的 JSON 配置：

```json
{
  "mcpServers": {
    "jvm-diag": {
      "command": "uvx",
      "args": ["jvm-diag-mcp", "--root", "/var/log/order-svc"]
    }
  }
}
```

还没发到 PyPI 时，从源码目录跑：`uvx --from . jvm-diag-mcp --root tests/fixtures`。

## 日志要怎么打

- GC 日志：JDK 9+ 加 `-Xlog:gc:file=gc.log:time,level,tags`。要用 `since` 按时间过滤，必须带 `time` 装饰器。
- 线程 dump：`jcmd <pid> Thread.print > threads.txt`（或 `jstack <pid>`）。

## 开发

```bash
uv sync
uv run pytest -q          # 解析用真实 JDK 17 输出，服务端在内存里连，不起进程
uv build                  # dist/ 下出 wheel 和 sdist
```

`tests/fixtures/` 里的两个文件是 `../fixtures-gen/` 下两个 Java 程序在 JDK 17 上真跑出来的。

版本规则见 [CHANGELOG.md](CHANGELOG.md)：工具名、参数名、返回格式都是对外接口。

## License

MIT
