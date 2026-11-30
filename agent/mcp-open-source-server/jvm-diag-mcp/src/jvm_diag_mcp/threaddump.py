"""解析 jcmd <pid> Thread.print / jstack 的输出：按状态数线程，找出谁拿着锁、谁在排队。纯函数。"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

HEAD = re.compile(r'^"(?P<name>[^"]+)"')
STATE = re.compile(r"java\.lang\.Thread\.State: (?P<state>[A-Z_]+)(?: \((?P<why>[^)]*)\))?")
WAITING_TO_LOCK = re.compile(r"- waiting to lock <(0x[0-9a-f]+)> \(a ([\w.$]+)\)")
LOCKED = re.compile(r"- locked <(0x[0-9a-f]+)>")
FRAME = re.compile(r"^\s+at (.+)$")


@dataclass
class Thread:
    name: str
    state: str = "JVM 内部"  # GC、编译线程等没有 java.lang.Thread.State 行
    why: str = ""
    frames: list[str] = field(default_factory=list)
    waiting_for: tuple[str, str] | None = None  # (锁地址, 锁的类型)
    holds: list[str] = field(default_factory=list)


def parse(lines: Iterable[str]) -> tuple[list[Thread], bool]:
    """返回 (线程列表, 是否报告了死锁)。"""
    threads: list[Thread] = []
    deadlock = False
    cur: Thread | None = None
    for line in lines:
        if "Found one Java-level deadlock" in line or "Found a total of" in line:
            deadlock = True
        if m := HEAD.match(line):
            cur = Thread(m["name"])
            threads.append(cur)
            continue
        if cur is None:
            continue
        if m := STATE.search(line):
            cur.state, cur.why = m["state"], m["why"] or ""
        elif m := WAITING_TO_LOCK.search(line):
            cur.waiting_for = (m[1], m[2])
        elif m := LOCKED.search(line):
            cur.holds.append(m[1])
        elif m := FRAME.match(line):
            cur.frames.append(m[1])
    return threads, deadlock


def summarize(threads: list[Thread], deadlock: bool = False, top: int = 3) -> str:
    if not threads:
        return "没认出线程。这个文件像不像 jcmd <pid> Thread.print 或 jstack 的输出？"
    states = Counter(t.state for t in threads)
    out = [f"线程 {len(threads)} 个：" + "，".join(f"{s} {n}" for s, n in states.most_common()) + "。"]
    if deadlock:
        out.append("dump 里报告了 Java 级死锁（Found one Java-level deadlock），先看文件末尾那一段。")
    waiters: dict[str, list[Thread]] = defaultdict(list)
    for t in threads:
        if t.waiting_for:
            waiters[t.waiting_for[0]].append(t)
    owners = {addr: t for t in threads for addr in t.holds}
    for addr, ws in sorted(waiters.items(), key=lambda kv: -len(kv[1]))[:top]:
        kind = ws[0].waiting_for[1]
        names = [w.name for w in ws]
        shown = "、".join(names[:4]) + (f" 等 {len(names)} 个" if len(names) > 4 else "")
        owner = owners.get(addr)
        if owner:
            app = [f for f in owner.frames if not f.startswith(("java.", "jdk.", "sun."))]
            where = (app or owner.frames or ["?"])[0]  # 跳过 JDK 自己的帧，指到业务代码
            why = f" ({owner.why})" if owner.why else ""
            out.append(f"锁 <{addr}>（{kind}）被 {owner.name} 拿着，它现在 {owner.state}{why}，停在 {where}；排队的：{shown}。")
        else:
            out.append(f"锁 <{addr}>（{kind}）有 {len(names)} 个线程在等（{shown}），dump 里没找到持有者。")
    if not waiters:
        out.append("没有线程在等对象锁（BLOCKED）。")
    return "\n".join(out)
