"""解析 JDK 9+ 统一日志（-Xlog:gc）里的停顿行。纯函数，不碰文件系统，单测直接喂字符串。

能认的行（JDK 17 G1 实测）：
[2026-11-30T23:37:23.509+0700][info][gc] GC(18) Pause Full (G1 Compaction Pause) 94M->39M(96M) 18.184ms
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

PAUSE = re.compile(r"GC\((\d+)\) (Pause [A-Za-z]+(?: \([^)]*\))*) (\d+)M->(\d+)M\((\d+)M\) ([\d.]+)ms")
TIME = re.compile(r"^\[\d{4}-\d\d-\d\dT(\d\d:\d\d):")  # time 装饰器；没有它就不能按时间过滤


@dataclass(frozen=True)
class Pause:
    gc_id: int
    kind: str
    before_mb: int
    after_mb: int
    heap_mb: int
    ms: float
    hhmm: str | None  # 日志没有 time 装饰器时为 None

    @property
    def full(self) -> bool:
        return self.kind.startswith("Pause Full")


def parse(lines: Iterable[str]) -> tuple[list[Pause], int]:
    """返回 (停顿列表, To-space exhausted 次数)。认不出的行跳过。"""
    pauses, exhausted = [], 0
    for line in lines:
        if "To-space exhausted" in line:
            exhausted += 1
        m = PAUSE.search(line)
        if not m:
            continue
        t = TIME.match(line)
        pauses.append(Pause(int(m[1]), m[2], int(m[3]), int(m[4]), int(m[5]), float(m[6]), t[1] if t else None))
    return pauses, exhausted


def summarize(pauses: list[Pause], exhausted: int = 0, since: str | None = None) -> str:
    """几行字的摘要：给模型看的，不是给人翻的原始日志。"""
    if since is not None:
        if pauses and pauses[0].hhmm is None:
            raise ValueError("这份日志没有 time 装饰器，不能按时间过滤；JVM 参数写成 -Xlog:gc:file=gc.log:time,level,tags")
        pauses = [p for p in pauses if p.hhmm is not None and p.hhmm >= since]
    scope = f"{since} 起" if since else "全程"
    if not pauses:
        return f"{scope}没有 GC 停顿记录。确认 JVM 开了 -Xlog:gc，以及时间范围对不对。"
    total = sum(p.ms for p in pauses)
    worst = max(pauses, key=lambda p: p.ms)
    fulls = [p for p in pauses if p.full]
    out = [f"{scope}：停顿 {len(pauses)} 次，合计 {total:.0f} ms，最长 {worst.ms:.0f} ms（GC({worst.gc_id}) {worst.kind}）。"]
    if fulls:
        detail = "；".join(f"{p.hhmm or '?'} {p.before_mb}M->{p.after_mb}M({p.heap_mb}M) {p.ms:.0f} ms" for p in fulls[-3:])
        out.append(f"Full GC {len(fulls)} 次，最近 {min(3, len(fulls))} 次：{detail}。")
        last = fulls[-1]
        live = last.after_mb / last.heap_mb
        if live >= 0.4:
            out.append(f"最后一次 Full GC 后堆里还剩 {live:.0%}：活着的对象多（大批量查询、缓存、泄漏），加堆只能推迟，不能根治。")
    else:
        out.append("没有 Full GC。")
    if exhausted:
        out.append(f"To-space exhausted {exhausted} 次：年轻代复制时老年代放不下，常在 Full GC 之前出现。")
    return "\n".join(out)
