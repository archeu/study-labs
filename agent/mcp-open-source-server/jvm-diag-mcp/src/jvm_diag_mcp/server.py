"""jvm-diag-mcp：只读的 JVM 诊断 MCP 服务端。

    uvx jvm-diag-mcp --root /var/log/order-svc        # stdio，给 Claude Code、IDE、自己的 agent 用
    JVM_DIAG_ROOT=/var/log/order-svc uvx jvm-diag-mcp  # 也可以用环境变量

三条“公开以后才要紧”的规矩：
1. 不写死任何路径和数据：读哪个目录由使用者传 --root，工具只能读这个目录下面的文件；
2. 工具名、参数名、返回格式是对外的接口：改名要升主版本号（见 CHANGELOG.md）；
3. 日志只写 stderr，stdout 留给协议。
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from pathlib import Path
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from pydantic import Field

from . import __version__, gclog, threaddump

log = logging.getLogger("jvm-diag-mcp")
READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
# 参数说明写进 JSON Schema（Field），不写在 docstring 的 Args 里：mcp 2.3.0 会把整段 docstring
# 原样当工具描述，Args 不会变成参数的 description
File = Annotated[str, Field(description="list_files 给出的相对路径，例如 order-svc-gc.log")]
MAX_BYTES = 64 * 1024 * 1024  # 再大的文件让使用者先切一段，别把服务端读爆


def build_server(root: Path) -> MCPServer:
    """工厂函数：测试里传一个临时目录就能拿到一个独立的服务端对象。"""
    root = root.resolve()
    mcp = MCPServer(
        "jvm-diag",
        version=__version__,
        instructions=(f"只读的 JVM 诊断工具，读 {root} 下面的 GC 日志和线程 dump，返回几行摘要。"
                      "不知道文件名先调 list_files；时间参数写 HH:MM。"),
    )

    def open_text(file: str) -> list[str]:
        p = (root / file).resolve()
        if not p.is_relative_to(root):
            raise ToolError(f"只能读 --root 目录下面的文件，{file!r} 在它外面")
        if not p.is_file():
            raise ToolError(f"{file!r} 不存在。先调 list_files 看看有哪些文件")
        size = p.stat().st_size
        if size > MAX_BYTES:
            raise ToolError(f"{file!r} 有 {size // 2**20} MB，超过 {MAX_BYTES // 2**20} MB 上限；先用 tail 或 grep 切出要看的那段")
        return p.read_text(encoding="utf-8", errors="replace").splitlines()

    @mcp.tool(annotations=READ_ONLY)
    def list_files(pattern: Annotated[str, Field(description="glob 通配，例如 *.log、*threads*")] = "*") -> str:
        """列出能读的诊断文件（GC 日志、线程 dump），带大小和修改时间。不知道文件名时先调它。"""
        files = sorted(p for p in root.rglob(pattern) if p.is_file())
        if not files:
            return f"{root} 下没有匹配 {pattern!r} 的文件"
        rows = [f"{p.relative_to(root)}  {p.stat().st_size / 1024:.0f} KB  "
                f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(p.stat().st_mtime))}" for p in files[:50]]
        more = f"\n……还有 {len(files) - 50} 个，换个更窄的 pattern" if len(files) > 50 else ""
        return "\n".join(rows) + more

    @mcp.tool(annotations=READ_ONLY)
    def gc_summary(
        file: File,
        since: Annotated[str | None, Field(description="只看这个时间以后，HH:MM，例如 20:06；日志要带 time 装饰器")] = None,
    ) -> str:
        """解析 JDK 9+ 的 GC 日志（-Xlog:gc），返回停顿次数、最长停顿、Full GC 和回收后堆占用。怀疑 GC 拖慢接口时用。"""
        if since is not None and not (len(since) == 5 and since[2] == ":" and since.replace(":", "").isdigit()):
            raise ToolError(f"since 要写成 HH:MM（例如 20:06），收到的是 {since!r}")
        pauses, exhausted = gclog.parse(open_text(file))
        try:
            return gclog.summarize(pauses, exhausted, since)
        except ValueError as e:
            raise ToolError(str(e)) from e

    @mcp.tool(annotations=READ_ONLY)
    def thread_dump_summary(file: File) -> str:
        """解析 jcmd <pid> Thread.print 或 jstack 的输出：各状态线程数，哪把锁被谁拿着、谁在排队，有没有死锁。"""
        threads, deadlock = threaddump.parse(open_text(file))
        return threaddump.summarize(threads, deadlock)

    return mcp


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="jvm-diag-mcp", description="只读的 JVM 诊断 MCP 服务端（stdio）")
    ap.add_argument("--root", default=os.environ.get("JVM_DIAG_ROOT", "."),
                    help="只读这个目录下的文件（默认取环境变量 JVM_DIAG_ROOT，再默认当前目录）")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(asctime)s %(name)s %(message)s")
    root = Path(args.root)
    if not root.is_dir():
        ap.error(f"--root {root} 不是目录")
    log.info("jvm-diag-mcp %s，只读 %s", __version__, root.resolve())
    build_server(root).run("stdio")


if __name__ == "__main__":
    main()
