"""把统计用在站 09 真跑过的几次评测上（每次 50 条，结果在 ../eval-dataset/runs/）。

    python3 eval-stats/main.py single                          # 每次评测的通过率，各自的 95% 区间
    python3 eval-stats/main.py pair base-@3-r1 pr57-@4-r1      # 两版逐条配对：b、c、噪声线、精确 p、差值区间
    python3 eval-stats/main.py size                            # 要多少条用例才看得出
    python3 eval-stats/main.py check                           # 验算：区间真有 95% 吗，噪声线会误报多少，样本量公式准不准
    python3 eval-stats/main.py twenty                          # 同一个 agent 考 20 次，每次的通过率和区间
"""

import json
import math
import random
import sys
from pathlib import Path

import stats as S

RUNS = Path(__file__).resolve().parent.parent / "eval-dataset" / "runs"
# 指标名 → (scores.json 里的字段, 字段为真是不是好事)
METRICS = {"通过": ("通过", True), "看过现场": ("看过现场", True), "说中": ("说中", True), "没怪错": ("怪错", False), "没编造数字": ("编造数字", False)}


def load(run):
    return {c["id"]: c for c in json.loads((RUNS / run / "scores.json").read_text())["cases"]}


def good(case, metric):
    key, positive = METRICS[metric]
    return bool(case[key]) == positive


def pct(x):
    return f"{100 * x:5.1f}%"


def single():
    print("每次 50 条，单个通过率的 95% 区间（Wilson）")
    for run in ("base-@3-r1", "base-@3-r2", "pr57-@4-r1", "fix-@5-r1", "tuned-@6-qwen17-r1"):
        rows = load(run)
        n = len(rows)
        for m in ("通过", "没怪错"):
            k = sum(good(c, m) for c in rows.values())
            lo, hi = S.wilson(k, n)
            wl, wh = S.wald(k, n)
            print(f"  {run:20s} {m:4s} {k:2d}/{n}  点估计 {pct(k / n)}   Wilson {pct(lo)} ~ {pct(hi)}   教科书公式 {pct(wl)} ~ {pct(wh)}")


def pair(base, cand):
    A, B = load(base), load(cand)
    ids = [i for i in A if i in B]
    print(f"{cand} 对 {base}，逐条配对，{len(ids)} 条")
    for m in METRICS:
        d = [int(good(B[i], m)) - int(good(A[i], m)) for i in ids]
        b, c = d.count(-1), d.count(1)
        lo, hi = S.bootstrap_diff(d)
        p = S.exact_p(b, c)
        verdict = "分不出" if p >= 0.05 else ("真变好" if c > b else "真变坏")
        print(f"  {m:6s} 变坏 {b:2d} 变好 {c:2d}  净 {c - b:+3d}  噪声线 {S.noise_line(b, c):3.1f}  精确 p = {p:.4f}（只问变坏 {S.p_worse(b, c):.4f}）  差值区间 {100 * lo:+5.0f} ~ {100 * hi:+4.0f} 个点  → {verdict}")
    for key in ("输出token", "秒"):
        d = [B[i][key] - A[i][key] for i in ids]
        lo, hi = S.bootstrap_diff(d)
        print(f"  {key:6s} 平均每条 {sum(d) / len(d):+7.1f}  差值区间 {lo:+7.1f} ~ {hi:+7.1f}")


def size():
    print("要多少条用例，才有八成把握看出这么大的净变化（两版各跑一遍、逐条配对）")
    print("  净变化      翻面 10%   翻面 20%   翻面 30%")
    for net in (0.20, 0.10, 0.05, 0.03):
        cells = [f"{S.cases_needed(f, net):6d} 条" if f >= net else "      —" for f in (0.1, 0.2, 0.3)]
        print(f"  {round(net * 100):2d} 个点    " + "   ".join(cells))
    print(f"不配对的话，40% → 50%：每一版 {S.cases_needed_unpaired(0.4, 0.5)} 条")
    print("一次都没出事，真实出事率最高还可能是多少（95% 上限）")
    for n in (10, 50, 100, 300, 1000):
        print(f"  0/{n:<4d} → {pct(S.zero_upper(n))}   3/n = {pct(3 / n)}")


def coverage(fn, n, p):
    """把 0…n 每种结果的概率加权，看区间盖住真值 p 的机会，精确算，不抽样。"""
    return sum(math.comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(n + 1) if fn(k, n)[0] <= p <= fn(k, n)[1])


def check():
    print("1. 名义 95% 的区间，真正盖住真值的比例（n = 50，精确计算）")
    for p in (0.04, 0.10, 0.30, 0.50):
        print(f"   真实通过率 {pct(p)}   教科书公式 {pct(coverage(S.wald, 50, p))}   Wilson {pct(coverage(S.wilson, 50, p))}")

    print("2. 改动其实没效果时，判成“变坏”的机会（翻面 m 条，精确计算）")
    for m in (3, 5, 8, 14, 30):
        pmf = [math.comb(m, b) / 2**m for b in range(m + 1)]
        line = sum(q for b, q in enumerate(pmf) if b - (m - b) > 2 * math.sqrt(m))
        exact = sum(q for b, q in enumerate(pmf) if b > m - b and S.exact_p(b, m - b) < 0.05)
        print(f"   m = {m:2d}   噪声线 2√m {pct(line)}   精确 p < 0.05 {pct(exact)}")

    print("3. 一次看多个指标，改动其实没效果，至少一个亮红灯的机会（每个 5%，按互相独立算）")
    print("   " + "   ".join(f"{k} 个 {pct(1 - 0.95**k)}" for k in (1, 4, 10, 20)))

    print("4. 样本量公式验算：按公式给的条数模拟 4000 次，精确 p < 0.05 且方向对的比例（目标约 80%）")
    rng = random.Random(7)
    for flip, net in ((0.2, 0.1), (0.3, 0.2), (0.1, 0.05)):
        n = S.cases_needed(flip, net)
        pc, pb = (flip + net) / 2, (flip - net) / 2
        hit = 0
        for _ in range(4000):
            b = c = 0
            for _ in range(n):
                x = rng.random()
                if x < pc:
                    c += 1
                elif x < pc + pb:
                    b += 1
            hit += c > b and S.exact_p(b, c) < 0.05
        print(f"   翻面 {pct(flip)}、净变化 {pct(net)}：{n} 条 → 看出来的比例 {pct(hit / 4000)}")

    print("5. 50 条各跑 3 遍，能当 150 条用吗？（用例通过概率：4 成 0.95、4 成 0.05、2 成 0.5）")
    ps = [0.95] * 40 + [0.05] * 40 + [0.5] * 20
    sims = {}
    for n, r in ((50, 1), (50, 3), (50, 20), (150, 1)):
        xs = []
        for _ in range(4000):
            total = 0
            for p in rng.choices(ps, k=n):
                total += sum(rng.random() < p for _ in range(r))
            xs.append(total / (n * r))
        mean = sum(xs) / len(xs)
        sims[(n, r)] = math.sqrt(sum((x - mean) ** 2 for x in xs) / len(xs))
    for (n, r), sd in sims.items():
        print(f"   {n:3d} 条 × {r:2d} 遍：通过率上下晃动约 ±{100 * 1.96 * sd:.1f} 个点")

    print("6. 改动没效果，每加跑 50 条就看一眼，p < 0.05 就停下来宣布（每条翻面的概率 20%，模拟 4000 次）")
    for looks in (1, 2, 5, 10, 20):
        hit = 0
        for _ in range(4000):
            b = c = 0
            for _ in range(looks):
                for _ in range(50):
                    x = rng.random()
                    b, c = b + (x < 0.1), c + (0.1 <= x < 0.2)
                if S.exact_p(b, c) < 0.05:
                    hit += 1
                    break
        print(f"   最多看 {looks:2d} 眼：误报 {pct(hit / 4000)}")


def twenty(seed=6):
    """真实通过率 40%，考 20 次，每次抽 50 条：每次得到的通过率和区间。页面 ④ 的那张图（种子挑的是漏 1 次的一组，换种子会漏 0～3 次）。"""
    rng = random.Random(seed)
    out = []
    for _ in range(20):
        k = sum(rng.random() < 0.4 for _ in range(50))
        lo, hi = S.wilson(k, 50)
        out.append((k, round(100 * lo, 1), round(100 * hi, 1), lo <= 0.4 <= hi))
    print(out)
    print("盖住 40% 的有", sum(o[3] for o in out), "次")


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:] or ["single"]
    {"single": single, "pair": pair, "size": size, "check": check, "twenty": twenty}[cmd](*rest)
