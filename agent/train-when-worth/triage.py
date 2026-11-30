"""站 11 共用：分诊任务的假告警、规则、提示词、判分和批量推理。

站 11 后面几页（数据飞轮、奖励、LoRA、GRPO、部署）都 import 这个文件：
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "train-when-worth")); import triage

告警全是仿照真实值班现场写的假数据：服务名、日志行都是编的，没有真实日志。
标准答案由规则算出：类型看日志里能说明根因的那一行（不是服务名）；级别看服务和数值。
"""

import json
import random
import re
import time

TYPES = ["GC", "数据库", "支付", "前端"]
LEVELS = ["P1", "P2", "P3"]

BACKEND = [f"order-{i:02d}" for i in range(1, 7)] + [f"pay-{i:02d}" for i in range(1, 4)] + \
          [f"search-{i:02d}" for i in range(1, 4)] + ["user-01", "user-02", "admin-01", "admin-02", "report-01", "report-02"]
FRONTEND = ["web-h5", "web-pc", "admin-web"]

DECISIVE = {
    "GC": [
        "[GC (Allocation Failure)] Full GC {ms}ms, heap 3.9G->3.7G",
        "[Full GC (Ergonomics)] {ms}ms, old gen 98% used",
        "java.lang.OutOfMemoryError: Java heap space",
        "[GC pause (G1 Evacuation Pause) (mixed) {ms}ms]",
    ],
    "数据库": [
        "HikariPool-1 - Connection is not available, request timed out after 30000ms",
        "Lock wait timeout exceeded; try restarting transaction",
        "slow query {s}s: SELECT * FROM orders WHERE user_id = ? ORDER BY created_at",
        "Deadlock found when trying to get lock; try restarting transaction",
    ],
    "支付": [
        "PayChannel[alipay] notify callback timeout after 5000ms",
        "PayChannel[wechat] sign verify failed, notify_id={nid}",
        "pay-gateway: upstream channel returned HTTP 503",
        "refund rejected by channel: SYSTEM_BUSY",
    ],
    "前端": [
        "Uncaught TypeError: Cannot read properties of undefined (reading 'price') at cart.js:212",
        "GET https://cdn.example.com/static/js/app.3f2a9c.js 404",
        "ChunkLoadError: Loading chunk 17 failed",
        "白屏上报 {n} 次/分钟，集中在 iOS 17 Safari",
    ],
}
NOISE_BACKEND = [
    "WARN {ctl}: request timeout after 2000ms",
    "[GC pause (G1 Evacuation Pause) (young) {young}ms]",
    "INFO HikariPool-1 - stats (total=20, active=3, idle=17)",
    "WARN upstream {up} slow response 1.8s",
    "INFO health check ok",
]
NOISE_FRONT = [
    "INFO nginx: GET /api/cart 200 0.31s",
    "WARN 首屏接口 /api/home 耗时 1.2s",
    "INFO CDN 命中率 97%",
]
CTL = ["OrderController", "PayController", "SearchController", "UserController", "ReportJob"]


def level_of(svc: str, err: float, p99: float) -> str:
    if svc.startswith(("admin-", "report-")):
        return "P3"
    if svc.startswith(("order-", "pay-")) and (err >= 5 or p99 >= 2.0):
        return "P1"
    return "P2"


def make_alert(rng: random.Random, typ: str | None = None) -> dict:
    """一条假告警：标题一行 + 3 行日志（1～2 行能说明根因，其余是症状或无关噪声）。"""
    typ = typ or rng.choice(TYPES)
    hh, mm, ss = rng.randint(0, 23), rng.randint(0, 59), rng.randint(0, 50)
    if typ == "前端":
        svc = rng.choice(FRONTEND)
        if rng.random() < 0.5:
            v = round(rng.uniform(1.5, 9.0), 1)
            head, err, p99 = f"{svc} 白屏率 {v}%（阈值 1%），持续 {rng.randint(2, 10)} 分钟", v, 0.0
        else:
            v = round(rng.uniform(3.0, 8.0), 1)
            head, err, p99 = f"{svc} 首屏 LCP {v}s（阈值 2.5s），持续 {rng.randint(2, 10)} 分钟", 0.0, 0.0
        noise = NOISE_FRONT
    else:
        svc = rng.choice(BACKEND)
        if rng.random() < 0.5:
            p99 = round(rng.choice([rng.uniform(0.9, 1.9), rng.uniform(2.0, 4.5)]), 1)
            err = 0.0
            head = f"{svc} 接口 P99 {p99}s（阈值 800ms），持续 {rng.randint(2, 10)} 分钟"
        else:
            err = round(rng.choice([rng.uniform(1.2, 4.9), rng.uniform(5.0, 18.0)]), 1)
            p99 = 0.0
            head = f"{svc} 错误率 {err}%（阈值 1%），持续 {rng.randint(2, 10)} 分钟"
        noise = NOISE_BACKEND
    fill = dict(ms=rng.randint(900, 2400), s=round(rng.uniform(2.0, 9.5), 1), nid=rng.randint(10**7, 10**8),
                n=rng.randint(30, 400), ctl=rng.choice(CTL), young=rng.randint(6, 25),
                up=rng.choice([s for s in BACKEND if s != svc]))
    lines = [t.format(**fill) for t in rng.sample(DECISIVE[typ], rng.choice([1, 1, 2]))]
    lines += [t.format(**fill) for t in rng.sample(noise, 3 - len(lines))]
    rng.shuffle(lines)
    stamped, s = [], ss
    for ln in lines:
        stamped.append(f"{hh:02d}:{mm:02d}:{s:02d} {ln}")
        s += rng.randint(1, 3)
    text = f"告警：{head}。\n日志：\n" + "\n".join(stamped)
    return {"alert": text, "type": typ, "level": level_of(svc, err, p99), "service": svc}


def eval_set(n_per_type: int = 12, seed: int = 2026) -> list[dict]:
    """固定的分诊评测集：每类 n 条，默认 48 条。和训练数据用不同的种子。"""
    rng = random.Random(seed)
    out = [make_alert(rng, t) for t in TYPES for _ in range(n_per_type)]
    rng.shuffle(out)
    return out


# ---------- 提示词 ----------
BARE = "你是告警分诊器。读下面的告警和日志，只输出一行 JSON：{\"type\": 类型, \"level\": 级别}。"
RULES = (
    "你是值班助手的告警分诊器。只输出一行 JSON：{\"type\": 类型, \"level\": 级别}。\n"
    "类型只能是 GC、数据库、支付、前端 之一。\n"
    "级别：下单或支付链路（order-*、pay-*）上，错误率 ≥ 5% 或 P99 ≥ 2s 为 P1；"
    "只影响后台和报表（admin-*、report-*）为 P3；其余为 P2。"
)
RULES_PLUS = RULES + (
    "\n注意：type 是故障根因的类别，要看日志里最能说明原因的那一行（Full GC、连接池超时、支付渠道报错、页面脚本报错），"
    "不是服务名；request timeout、young GC 十几毫秒这类行只是症状或正常现象。"
)


def shots(k_per_type: int = 1, seed: int = 7) -> list[dict]:
    rng = random.Random(seed)
    return [make_alert(rng, t) for _ in range(k_per_type) for t in TYPES]


def answer(ex: dict) -> str:
    return json.dumps({"type": ex["type"], "level": ex["level"]}, ensure_ascii=False)


def messages(system: str, alert: str, examples: list[dict] = ()) -> list[dict]:
    msgs = [{"role": "system", "content": system}]
    for ex in examples:
        msgs += [{"role": "user", "content": ex["alert"]}, {"role": "assistant", "content": answer(ex)}]
    return msgs + [{"role": "user", "content": alert}]


# ---------- 判分 ----------
def parse(text: str):
    m = re.search(r"\{.*?\}", text, re.S)
    try:
        obj = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def score(text: str, gold: dict) -> dict:
    obj = parse(text)
    ok = obj is not None
    t = ok and obj.get("type") == gold["type"]
    lv = ok and obj.get("level") == gold["level"]
    return {"json": ok, "type": bool(t), "level": bool(lv), "both": bool(t and lv)}


# ---------- 推理 ----------
def load(model_name: str, dtype=None):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(model_name)
    tok.padding_side = "left"
    model = AutoModelForCausalLM.from_pretrained(model_name, dtype=dtype or torch.float32).eval()
    return model, tok


def predict(model, tok, convs: list[list[dict]], batch: int = 8, max_new_tokens: int = 24) -> tuple[list[str], dict]:
    """贪心解码一批对话，左侧补齐。返回答案和统计（提示 token 数、每条耗时）。"""
    import torch
    outs, n_prompt, t0 = [], [], time.time()
    for i in range(0, len(convs), batch):
        texts = [tok.apply_chat_template(c, add_generation_prompt=True, tokenize=False, enable_thinking=False)
                 for c in convs[i:i + batch]]
        enc = tok(texts, return_tensors="pt", padding=True)
        n_prompt += enc.attention_mask.sum(1).tolist()
        with torch.no_grad():
            gen = model.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False)
        outs += [tok.decode(g[enc.input_ids.shape[1]:], skip_special_tokens=True).strip() for g in gen]
    return outs, {"prompt_tokens": sum(n_prompt) / len(n_prompt), "sec_per_item": (time.time() - t0) / len(convs)}


if __name__ == "__main__":
    for ex in eval_set()[:4]:
        print(ex["alert"], "\n=>", answer(ex), ex["service"], "\n")
