"""五个专家方向，按四个维度打分排名，再看排名对权重有多敏感。

    python3 agent/choose-expert-direction/choose.py
    python3 agent/choose-expert-direction/choose.py --interest 2,3,3,5,2   # 换成你自己的兴趣分（顺序同 DIRS）

“需求”来自 AI 地图对照的 26 份招聘要求（2025-06～2026-11）；“优势”“作品”是按前 11 站的记录给的判断，理由写在 WHY 里。
兴趣只有你自己知道，默认都给 3。只用标准库。
"""

import argparse
import random

DIRS = ["Agent Infra 与 AI 网关", "企业 Java 与 AI 集成", "编码 agent 与开发者工具", "深入后训练与 RL", "多模态与 computer use"]
# 需求、优势、作品可行，1～5
SCORES = {
    "Agent Infra 与 AI 网关": (5, 5, 5),
    "企业 Java 与 AI 集成": (5, 5, 4),
    "编码 agent 与开发者工具": (3, 3, 4),
    "深入后训练与 RL": (2, 2, 1),
    "多模态与 computer use": (1, 1, 2),
}
WHY = {
    "Agent Infra 与 AI 网关": "需求：可观测成本稳定性 12/26、部署 9、安全权限审计 8；优势：限流、网关、高并发排障是 Java 架构老本行；作品：网关、队列、压测在 2 核 CPU 上都能做（站 10 做过）",
    "企业 Java 与 AI 集成": "需求：接受 Java 13/26、业务系统集成 11、低代码 9；优势：Spring、业务系统；作品：Spring AI 接本机小模型能跑，但大模型效果要 API key",
    "编码 agent 与开发者工具": "需求：AI 编程工具 4/26，MCP 和 Skills 11 算一半；优势：天天用 Claude Code，站 12 做了一个 MCP 包；作品：插件、MCP 服务端都能在本机做",
    "深入后训练与 RL": "需求：6/26，其中 4 份是加分项或算法岗；优势：站 11 跑通过一次，数学和 PyTorch 薄；作品：本机 GRPO 每步约 173 秒，深入要 GPU",
    "多模态与 computer use": "需求：内容生成、多模态 3/26；优势：几乎没有；作品：要视觉模型和图形界面，本机小模型很难做出像样的结果",
}
DEFAULT_W = (0.3, 0.3, 0.2, 0.2)  # 需求、优势、作品、兴趣


def rank(weights, interest):
    total = sum(weights)
    w = [x / total for x in weights]
    rows = [(sum(a * b for a, b in zip(w, (*SCORES[d], interest[i]))), d) for i, d in enumerate(DIRS)]
    return sorted(rows, reverse=True)


def robustness(interest, n=10000, seed=7):
    """权重在四维单纯形上均匀随机取 n 组，数每个方向排第一的次数。"""
    rnd = random.Random(seed)
    wins = dict.fromkeys(DIRS, 0)
    for _ in range(n):
        cuts = sorted(rnd.random() for _ in range(3))
        w = (cuts[0], cuts[1] - cuts[0], cuts[2] - cuts[1], 1 - cuts[2])
        wins[rank(w, interest)[0][1]] += 1
    return {d: wins[d] / n for d in DIRS}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--interest", default="3,3,3,3,3", help="五个方向的兴趣分，逗号分隔，顺序同 DIRS")
    interest = [int(x) for x in ap.parse_args().interest.split(",")]
    print("默认权重 需求 0.3 · 优势 0.3 · 作品 0.2 · 兴趣 0.2；兴趣 =", interest)
    for s, d in rank(DEFAULT_W, interest):
        print(f"  {s:.2f}  {d}")
    print("\n1 万组随机权重下排第一的比例：")
    for d, p in sorted(robustness(interest).items(), key=lambda kv: -kv[1]):
        print(f"  {p:6.1%}  {d}")
    print("\n打分理由：")
    for d in DIRS:
        print(f"  {d}：{WHY[d]}")


if __name__ == "__main__":
    main()
