"""从学习仓库的日志里拼出复盘草稿：先摆事实（时间线、计划 vs 实际、证据缺口），原因和改进项留给你写。

    python3 agent/retro-learning-log/retro.py /home/ubuntu/claude/study > 复盘草稿.md

只读三样东西，都在 study-notes 仓库里：git 历史、AI 地图 agent/roadmap.html 的计划日期和节点进度（data-s）、
提交信息里的“进度：”。只用标准库。
"""

from __future__ import annotations

import collections
import datetime as dt
import re
import subprocess
import sys
from pathlib import Path

STATE = {"0": "未开始", "1": "读懂", "2": "跑通", "3": "讲出", "4": "用上"}


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout


def first_added(repo: Path) -> dict[str, str]:
    """每个文件第一次进仓库的日期（一次 git log 拿全）。"""
    out, day = {}, None
    for ln in git(repo, "log", "--reverse", "--diff-filter=A", "--name-only", "--format=@%ad", "--date=short").splitlines():
        if ln.startswith("@"):
            day = ln[1:]
        elif ln.strip():
            out.setdefault(ln.strip(), day)
    return out


def stations(roadmap: str) -> list[dict]:
    res = []
    for m in re.finditer(r'<details class="st" id="st(\d+)"[^>]*data-from="([\d-]+)" data-to="([\d-]+)"[^>]*>(.*?)</details>', roadmap, re.S):
        body = m[4]
        name = re.search(r"<b>([^<]+)</b>", body)[1]
        nodes = []  # (进度, 名字, 页面文件或 None)；节点文字里可能夹着 <span class="nv">v2</span>
        for li in re.finditer(r'<li class="nd"[^>]*data-s="(\d)"[^>]*>(.*?)</li>', body, re.S):
            page = re.search(r'<a class="hp" href="([^"]+)"', li[2])
            nodes.append((li[1], re.sub(r"<[^>]+>", "", li[2].split("<a ")[0]).strip(), page[1] if page else None))
        pano = re.search(r'class="pano-a" href="([^"]+)"', body)
        res.append({"no": m[1], "name": name, "from": m[2], "to": m[3], "nodes": nodes, "pano": pano[1] if pano else None})
    return res


def main() -> None:
    repo = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    added = first_added(repo)
    sts = stations((repo / "agent" / "roadmap.html").read_text(encoding="utf-8"))
    subjects = git(repo, "log", "--format=%ad\t%s", "--date=short").splitlines()
    today = dt.date.today().isoformat()
    progress = [s for s in subjects if s.split("\t", 1)[1].startswith("进度")]

    out = [f"# 学习复盘草稿（截至 {today}，由 retro.py 从日志生成）", "",
           "> 这一份只摆事实。原因、改进项由你写，写之前别改上面的数字。", ""]

    # 1 时间线
    pages = sorted((d, f) for f, d in added.items() if f.startswith("agent/") and f.endswith(".html"))
    out += ["## 1. 时间线", "",
            f"- {pages[0][0]}：AI 主线第一页（{pages[0][1]}）",
            f"- {sts[0]['from']}：计划开课（地图 v2，{len(sts)} 站，排到 {sts[-1]['to']}）"]
    for s in sts:
        if s["pano"]:
            out.append(f"- {added.get('agent/' + s['pano'], '?')}：站 {s['no']} 全景页（计划 {s['from']} 开始）")
    out += [f"- {today}：AI 主线页面共 {len(pages)} 页；“进度：”提交 {len(progress)} 次", ""]

    # 2 计划 vs 实际
    out += ["## 2. 计划 vs 实际", "", "| 站 | 计划 | 页面实际（首页～末页） | 有页 / 知识点 | 进度分布 |", "|---|---|---|---|---|"]
    states = collections.Counter()
    for s in sts:
        days = sorted(added[f"agent/{h}"] for _, _, h in s["nodes"] if h and f"agent/{h}" in added)
        cnt = collections.Counter(STATE[d] for d, _, _ in s["nodes"])
        states.update(cnt)
        span = f"{days[0]}～{days[-1]}" if days else "—"
        out.append(f"| {s['no']} {s['name']} | {s['from']}～{s['to']} | {span} | {sum(1 for *_, h in s['nodes'] if h)}/{len(s['nodes'])} | "
                   + "、".join(f"{k} {v}" for k, v in cnt.items()) + " |")
    out += ["", f"全部 {sum(states.values())} 个知识点：" + "、".join(f"{k} {v}" for k, v in states.items()) + "。", ""]

    # 3 投入
    weeks = collections.Counter()
    areas = collections.Counter()
    for f, d in added.items():
        if f.endswith(".html") and "/" in f and d >= pages[0][0]:  # 从 AI 主线第一页那天算起
            y, w, _ = dt.date.fromisoformat(d).isocalendar()
            weeks[f"{y}-W{w:02d}"] += 1
            areas["AI 主线" if f.startswith("agent/") else "Java 和基础"] += 1
    out += ["## 3. 投入：每周新增页面", "", "| 周 | 页数 |", "|---|---|"]
    out += [f"| {w} | {n} |" for w, n in sorted(weeks.items())]
    out += ["", "按板块：" + "、".join(f"{k} {v}" for k, v in areas.items()) + f"。提交共 {len(subjects)} 次。", ""]

    # 4 证据缺口
    out += ["## 4. 证据缺口", "",
            f"- 页面完成有信号（上线返回 200），学会没有：“进度：”提交 {len(progress)} 次。",
            f"- 地图上标到“讲出”及以上的知识点：{states.get('讲出', 0) + states.get('用上', 0)} 个。", ""]

    # 5 留给你
    out += ["## 5. 留给你写（AAR 四问）", "",
            "1. 原来打算怎样？（一两句，引用地图和计划）",
            "2. 实际发生了什么？（只引用上面的数字）",
            "3. 为什么有差别？（5 个为什么，追到流程，不追到“我不够自律”）",
            "4. 下一段怎么做？（最多 3 条改进项：动作、触发点、怎么检验）", ""]
    print("\n".join(out))


if __name__ == "__main__":
    main()
