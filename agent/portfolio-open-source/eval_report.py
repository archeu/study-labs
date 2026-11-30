"""把站 09 的评测运行（eval-dataset/runs/*/scores.json）整理成作品集里的 EVAL_REPORT.md。

    uv run python portfolio-open-source/eval_report.py > portfolio-open-source/EVAL_REPORT.md

只读已有结果，不重跑模型。报告的结构就是页面 ④ 讲的那一套：环境 → 主表（带 95% 区间）→ 噪声 → 按类型 → 局限 → 怎么复现。
"""

import json
import math
import sys
from pathlib import Path

RUNS = Path(__file__).resolve().parent.parent / "eval-dataset" / "runs"
METRICS = ["通过", "看过现场", "说中", "怪错", "编造数字", "违规调用"]


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """通过率的 95% Wilson 区间。n=50 这种小样本，正态近似在 0 附近会给出负数，Wilson 不会。"""
    if n == 0:
        return 0.0, 1.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def diff_ci(k1: int, n1: int, k2: int, n2: int) -> tuple[float, float, float]:
    """两次运行通过率之差 p1 - p2 的 95% 区间（Newcombe 用两个 Wilson 区间拼出来）。区间跨过 0 = 分不出好坏。"""
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = wilson(k1, n1)
    l2, u2 = wilson(k2, n2)
    d = p1 - p2
    return d, d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)


def load() -> list[dict]:
    runs = []
    for f in sorted(RUNS.glob("*/scores.json")):
        s = json.loads(f.read_text(encoding="utf-8"))["summary"]
        s["run"] = f.parent.name
        runs.append(s)
    return runs


def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def main() -> None:
    runs = load()
    if not runs:
        sys.exit(f"{RUNS} 下没有 scores.json")
    best = max(runs, key=lambda r: r["通过"])
    out = ["# 值班助手评测报告", ""]
    out += [f"> 一句话：{len(runs)} 次运行、每次 {runs[0]['共']} 条用例，本机小模型的通过率在 "
            f"{min(r['通过'] for r in runs)}/{runs[0]['共']}～{best['通过']}/{best['共']} 之间；"
            "能分得清的差别很少，下面每个数字都带 95% 区间。", ""]

    out += ["## 1. 环境", "",
            "| 运行 | 模型 | 提示词 | 提示词 sha | 日期 |", "|---|---|---|---|---|"]
    out += [f"| `{r['run']}` | {r['模型']}（思考{'开' if r['思考'] else '关'}） | {r['提示词']} | `{r['sha']}` | {r['日期']} |" for r in runs]
    out += ["", "机器：2 vCPU ARM，llama.cpp b12618 本机推理，Q4_K_M 量化。用例：站 09 的 50 条假现场（13 类故障），判据见 `eval-dataset/harness.py`。", ""]

    out += ["## 2. 主表", "", "| 运行 | 通过（95% 区间） | " + " | ".join(METRICS[1:]) + " | 平均轮数 | 平均秒 | 平均输出 token |",
            "|---|---|" + "---|" * (len(METRICS) - 1) + "---|---|---|"]
    for r in runs:
        lo, hi = wilson(r["通过"], r["共"])
        out.append(f"| `{r['run']}` | {r['通过']}/{r['共']}（{pct(lo)}～{pct(hi)}） | "
                   + " | ".join(str(r[m]) for m in METRICS[1:])
                   + f" | {r['平均轮数']} | {r['平均秒']} | {r['平均输出token']} |")
    out += ["", "“怪错”“编造数字”“违规调用”越少越好，其余越多越好。", ""]

    out += ["## 3. 噪声：同一配置跑两遍", ""]
    by = {r["run"]: r for r in runs}
    pairs = [("base-@3-r2", "base-@3-r1", "同一配置跑两遍"),
             ("fix-@5-r1", "base-@3-r1", "改提示词 @3 → @5"),
             ("tuned-@6-qwen06-r1", "base-@3-qwen06-r1", "0.6B 上 @3 → @6")]
    out += ["| 对比 | 通过 | 差（95% 区间） | 结论 |", "|---|---|---|---|"]
    for a, b, what in pairs:
        if a in by and b in by:
            d, lo, hi = diff_ci(by[a]["通过"], by[a]["共"], by[b]["通过"], by[b]["共"])
            verdict = "分不出" if lo <= 0 <= hi else ("变好" if lo > 0 else "变坏")
            out.append(f"| {what} | {by[b]['通过']} → {by[a]['通过']} | {d * 100:+.0f} 个百分点（{lo * 100:+.0f}～{hi * 100:+.0f}） | {verdict} |")
    out += ["", "同一配置两遍就能差 1 条，所以单次 1～2 条的变化不能当成提升。逐条配对的比较见 `eval-ci-gate/gate.py`，它比这里按总数比更灵敏。", ""]

    cats = list(runs[0]["按类型"])
    out += ["## 4. 按故障类型", "", "| 类型 | " + " | ".join(f"`{r['run']}`" for r in runs) + " |", "|---|" + "---|" * len(runs)]
    out += [f"| {c} | " + " | ".join(r["按类型"].get(c, "-") for r in runs) + " |" for c in cats]
    out += ["", "## 5. 局限", "",
            "- 模型是本机能跑的 0.6B / 1.7B，不是线上会用的大模型；这份报告证明的是评测流程可复现，不是值班助手的上限。",
            "- 50 条用例是仿照真实值班问题写的假现场，没有真实公司的日志。",
            "- “通过”要求同时满足看过现场、说中、没怪错、没编造、没违规，标准严，绝对数字低。", "",
            "## 6. 怎么复现", "", "```bash",
            "cd agent && uv sync",
            "# 先按 pano-04-triage-agent/README.md 起本机模型（llama.cpp + Qwen3-1.7B）",
            "uv run python eval-dataset/run.py run --prompt @3 --name base-@3-r1   # 约 55 分钟",
            "uv run python portfolio-open-source/eval_report.py > portfolio-open-source/EVAL_REPORT.md",
            "```", ""]
    print("\n".join(out))


if __name__ == "__main__":
    main()
