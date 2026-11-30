"""只读的 JVM 诊断 MCP 服务端。版本号只在 pyproject.toml 里写一次，这里从安装元数据读。"""

from importlib.metadata import version

__version__ = version("jvm-diag-mcp")
