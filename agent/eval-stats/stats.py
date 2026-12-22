"""评测够用的那几个统计量，只用标准库。每个函数对应页面上的一节。"""

import math
import random


def wald(k, n, z=1.96):
    """教科书第一条公式：p ± z·√(p(1−p)/n)。k 靠近 0 或 n 时不准，留着做对照。"""
    p = k / n
    d = z * math.sqrt(p * (1 - p) / n)
    return p - d, p + d


def wilson(k, n, z=1.96):
    """n 条里过了 k 条，真实通过率的 95% 区间（Wilson）。单个通过率一律用它。"""
    p, zz = k / n, z * z
    mid = (p + zz / (2 * n)) / (1 + zz / n)
    d = z / (1 + zz / n) * math.sqrt(p * (1 - p) / n + zz / (4 * n * n))
    return max(0.0, mid - d), min(1.0, mid + d)


def exact_p(b, c):
    """翻面的 b + c 条里，如果往哪边翻纯属抛硬币，出现“这么偏或更偏”的概率（双侧，McNemar 精确检验）。"""
    m = b + c
    if m == 0:
        return 1.0
    tail = sum(math.comb(m, i) for i in range(min(b, c) + 1)) / 2**m
    return min(1.0, 2 * tail)


def p_worse(b, c):
    """只问“变坏了没有”（单侧）：纯属抛硬币时，变坏的条数达到 b 或更多的概率。门禁只拦变坏，用这个。"""
    m = b + c
    return sum(math.comb(m, i) for i in range(b, m + 1)) / 2**m if m else 1.0


def noise_line(b, c):
    """前面几页用的近似：|b − c| 超过 2√(b+c) 才不像碰巧。"""
    return 2 * math.sqrt(b + c)


def bootstrap_diff(diffs, times=10_000, seed=7):
    """逐条的差（−1 变坏、0 没变、+1 变好，或者任何数，比如 token、秒），有放回地重抽，取中间 95%。"""
    rng, n = random.Random(seed), len(diffs)
    means = sorted(sum(rng.choices(diffs, k=n)) / n for _ in range(times))
    return means[int(times * 0.025)], means[int(times * 0.975) - 1]


def cases_needed_unpaired(p1, p2, power_z=0.84, z=1.96):
    """不配对（两版各考各的题）时，每一版要多少条。拿来和 cases_needed 对照。"""
    m = (p1 + p2) / 2
    return math.ceil((z * math.sqrt(2 * m * (1 - m)) + power_z * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2 / (p1 - p2) ** 2)


def cases_needed(flip, net, power_z=0.84, z=1.96):
    """要多少条用例，才有八成把握看出“净变化 net”。flip 是翻面的比例，net 是净变化的比例。"""
    return math.ceil((z * math.sqrt(flip) + power_z * math.sqrt(flip - net * net)) ** 2 / (net * net))


def zero_upper(n):
    """n 条里一次都没出事，真实出事率的 95% 上限。n 大时约等于 3 / n。"""
    return 1 - 0.05 ** (1 / n)
