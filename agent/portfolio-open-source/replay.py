"""make demo 不需要 key 的做法：录制回放。

录制：真调一次模型，把“请求 → 响应”按请求的指纹存成 JSON。
回放：按同样的方法算指纹，查表返回；查不到就报错，绝不悄悄去调真模型（那会花别人的钱，也会让 demo 结果漂移）。

    python3 portfolio-open-source/replay.py      # 自带一段演示：稳定指纹 vs 带时间戳的提示词
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections.abc import Callable
from pathlib import Path

VOLATILE = [
    (re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:\.\d+)?"), "<TIME>"),  # 时间戳
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"), "<UUID>"),  # 请求 id
]


def fingerprint(request: dict, normalize: bool = True) -> str:
    """请求的指纹：模型、system、messages、tools 排序后序列化再哈希。normalize 把易变字段换成占位符。"""
    text = json.dumps({k: request.get(k) for k in ("model", "system", "messages", "tools")}, ensure_ascii=False, sort_keys=True)
    if normalize:
        for pat, repl in VOLATILE:
            text = pat.sub(repl, text)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class ReplayMiss(RuntimeError):
    pass


class Recorder:
    def __init__(self, cassette: Path, mode: str, live: Callable[[dict], dict] | None = None, normalize: bool = True):
        self.cassette, self.mode, self.live, self.normalize = cassette, mode, live, normalize
        self.tape: dict[str, dict] = json.loads(cassette.read_text()) if cassette.exists() else {}
        self.hits = self.misses = 0

    def create(self, **request) -> dict:
        key = fingerprint(request, self.normalize)
        if self.mode == "record":
            self.tape[key] = self.live(request)
            self.cassette.write_text(json.dumps(self.tape, ensure_ascii=False, indent=1))
            return self.tape[key]
        if key in self.tape:
            self.hits += 1
            return self.tape[key]
        self.misses += 1
        raise ReplayMiss(f"回放里没有这次请求（指纹 {key}）：重新录制，或检查提示词里是不是混进了每次都变的东西")


def _demo() -> None:
    import tempfile

    def fake_model(req: dict) -> dict:  # 代替真模型：演示只关心指纹，不关心回答
        return {"content": [{"type": "text", "text": f"第 {len(req['messages'])} 轮的回答"}]}

    def system_prompt(with_time: bool) -> str:
        now = time.strftime("%Y-%m-%dT%H:%M:%S") + f".{time.time_ns() % 10**6:06d}"
        return "你是值班助手。" + (f"当前时间 {now}。" if with_time else "")

    def conversation(rec: Recorder, with_time: bool) -> None:
        msgs = []
        for turn in range(5):
            msgs.append({"role": "user", "content": f"告警 alert-7f3a 第 {turn + 1} 步"})
            try:
                rec.create(model="claude-x", system=system_prompt(with_time), messages=list(msgs), tools=[])
            except ReplayMiss:
                pass

    with tempfile.TemporaryDirectory() as d:
        for with_time in (False, True):
            for normalize in (True, False):
                tape = Path(d) / f"t{with_time}{normalize}.json"
                conversation(Recorder(tape, "record", fake_model, normalize), with_time)
                time.sleep(1.1)  # 回放发生在“另一天”：时间戳变了
                rp = Recorder(tape, "replay", normalize=normalize)
                conversation(rp, with_time)
                print(f"system 带时间戳={'是' if with_time else '否'}  指纹去掉易变字段={'是' if normalize else '否'}  "
                      f"回放命中 {rp.hits}/5")


if __name__ == "__main__":
    _demo()
