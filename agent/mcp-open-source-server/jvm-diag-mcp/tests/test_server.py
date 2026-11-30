"""两层测试：解析函数直接喂真实的 JDK 17 输出；服务端用 Client(mcp) 在内存里连，不起进程。

    uv run pytest -q
"""

from pathlib import Path

import pytest
from mcp import Client

from jvm_diag_mcp import gclog, threaddump
from jvm_diag_mcp.server import build_server

FIX = Path(__file__).parent / "fixtures"
pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def mcp():
    return build_server(FIX)


# ---- 解析：fixtures 是本机 JDK 17 真跑出来的（GcStorm.java、LockPileup.java） ----

def test_gc_log_full_gcs():
    pauses, exhausted = gclog.parse((FIX / "order-svc-gc.log").read_text().splitlines())
    fulls = [p for p in pauses if p.full]
    assert len(fulls) == 2 and exhausted == 2
    assert (fulls[0].before_mb, fulls[0].after_mb, fulls[0].heap_mb) == (94, 39, 96)


def test_gc_log_without_time_decorator_cannot_filter():
    pauses, _ = gclog.parse(["[0.345s][info][gc] GC(0) Pause Young (Normal) (G1 Evacuation Pause) 24M->3M(256M) 2.345ms"])
    assert len(pauses) == 1 and pauses[0].hhmm is None
    with pytest.raises(ValueError, match="time 装饰器"):
        gclog.summarize(pauses, since="20:06")


def test_thread_dump_finds_lock_owner():
    threads, deadlock = threaddump.parse((FIX / "order-svc-threads.txt").read_text().splitlines())
    text = threaddump.summarize(threads, deadlock)
    assert "BLOCKED 8" in text
    assert "被 export-worker-1 拿着" in text and not deadlock


# ---- 服务端：对外的接口 ----

async def test_tools_are_the_public_contract(mcp):
    async with Client(mcp) as c:
        tools = {t.name: t for t in (await c.list_tools()).tools}
    assert set(tools) == {"list_files", "gc_summary", "thread_dump_summary"}
    assert tools["gc_summary"].input_schema["required"] == ["file"]
    assert all(t.annotations.read_only_hint for t in tools.values())


async def test_gc_summary_over_mcp(mcp):
    async with Client(mcp) as c:
        r = await c.call_tool("gc_summary", {"file": "order-svc-gc.log"})
    assert not r.is_error
    assert "Full GC 2 次" in r.content[0].text


async def test_path_outside_root_is_refused(mcp):
    async with Client(mcp) as c:
        r = await c.call_tool("gc_summary", {"file": "../../../../etc/passwd"})
    assert r.is_error and "--root" in r.content[0].text


async def test_bad_since_is_readable(mcp):
    async with Client(mcp) as c:
        r = await c.call_tool("gc_summary", {"file": "order-svc-gc.log", "since": "8点"})
    assert r.is_error and "HH:MM" in r.content[0].text
