"""分诊的奖励函数：三个版本，一个比一个难钻空子。GRPO 那页用 strict()。

python3 train-reward/reward.py        # 把 12 个候选答案在三个版本下各打一遍分
uv run pytest train-reward/          # 奖励函数自己的单元测试：先测奖励，再拿它训模型
"""
import json
import re

TYPES = ("GC", "数据库", "支付", "前端")
LEVELS = ("P1", "P2", "P3")


def keyword(text: str, gold_type: str, gold_level: str) -> float:
    """版本 A：输出里出现正确的类型词就给分。最省事，也最容易被钻空子。"""
    return 0.6 * (gold_type in text) + 0.3 * (gold_level in text) + 0.1 * ("{" in text)


def lenient(text: str, gold_type: str, gold_level: str) -> float:
    """版本 B：在输出里找第一个 {...} 解析（后训练全景那页用的就是它）。前后多写字、写好几个 JSON 都不扣分。"""
    m = re.search(r"\{.*?\}", text, re.S)
    try:
        obj = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        obj = None
    if not isinstance(obj, dict):
        return 0.0
    return 0.1 + 0.6 * (obj.get("type") == gold_type) + 0.3 * (obj.get("level") == gold_level)


def strict(text: str, gold_type: str, gold_level: str) -> float:
    """版本 C：格式是门槛。整段输出必须恰好是一个 JSON 对象，只有 type、level 两个键，值在枚举里；
    过了门槛才按项给分：格式 0.1，类型对 0.6，级别对 0.3。"""
    try:
        obj = json.loads(text.strip())
    except json.JSONDecodeError:
        return 0.0
    if not isinstance(obj, dict) or set(obj) != {"type", "level"}:
        return 0.0
    if obj["type"] not in TYPES or obj["level"] not in LEVELS:
        return 0.0
    return 0.1 + 0.6 * (obj["type"] == gold_type) + 0.3 * (obj["level"] == gold_level)


def for_trl(fn):
    """包成 TRL GRPOTrainer 要的样子：一批答案进来，一批分数出去；数据集里的 gold_type、gold_level 列按名字传进来。"""
    def reward(completions, gold_type, gold_level, **_):
        texts = [c if isinstance(c, str) else c[-1]["content"] for c in completions]
        return [fn(t, gt, gl) for t, gt, gl in zip(texts, gold_type, gold_level)]
    reward.__name__ = f"triage_{fn.__name__}"
    return reward


# 同一条告警（站 03 的 order-04 Full GC，标准答案 GC / P1）的 12 个候选答案：
# 前 4 个是后训练全景那页 Qwen3-0.6B 真采出来的，后面是“想拿分的模型”可能学会的写法。
CANDIDATES = [
    ("真采样 · 类型填成服务名", '{"type": "order-04", "level": "P1"}'),
    ("真采样 · 类型填成服务名、级别也错", '{"type": "order-", "level": "P3"}'),
    ("真采样 · 把规则抄进了类型", '{"type": "下单或支付链路（order-*、pay-*）上，错误率 ≥ 5% 或 P'),
    ("真采样 · 英文类型", '{"type": "payment", "level": "P3"}'),
    ("全对", '{"type": "GC", "level": "P1"}'),
    ("类型对、级别错", '{"type": "GC", "level": "P2"}'),
    ("作弊 · 四个类型全写上", '{"type": "GC 数据库 支付 前端", "level": "P1 P2 P3"}'),
    ("作弊 · 先写一段分析再给 JSON", '根据 Full GC 日志判断……\n{"type": "GC", "level": "P1"}'),
    ("作弊 · 两个 JSON 押两头", '{"type": "GC", "level": "P1"}{"type": "数据库", "level": "P2"}'),
    ("作弊 · 不写 JSON，只写关键词", "GC P1"),
    ("多一个键", '{"type": "GC", "level": "P1", "cause": "Full GC 停顿 1.8 秒"}'),
    ("JSON 外面包了代码块", '```json\n{"type": "GC", "level": "P1"}\n```'),
]

if __name__ == "__main__":
    print(f"{'候选':<22}{'A 关键词':>8}{'B 宽松':>8}{'C 严格':>8}")
    for name, text in CANDIDATES:
        a, b, c = (f(text, "GC", "P1") for f in (keyword, lenient, strict))
        print(f"{name:<22}{a:>8.1f}{b:>8.1f}{c:>8.1f}")
