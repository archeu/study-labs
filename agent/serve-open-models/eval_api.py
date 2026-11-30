"""通过 OpenAI 兼容接口（/v1/chat/completions）评测一个推理服务：同一份 48 条分诊评测集，并发 N 个请求。

python3 serve-open-models/eval_api.py http://127.0.0.1:8011 triage 8                 # vLLM，model=triage（LoRA）
python3 serve-open-models/eval_api.py http://127.0.0.1:11435 triage-0.6b 1 ollama    # Ollama
python3 serve-open-models/eval_api.py http://127.0.0.1:11435 triage-0.6b 1 none      # 不关思考，看会怎样
纯标准库：urllib + 线程池。调用方只认 URL 和模型名；唯一和框架有关的，是“关掉 Qwen3 的思考”这个开关怎么传。
"""
import json
import statistics
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "train-when-worth"))
import triage  # noqa: E402


# 训练时提示词末尾是一段空的 <think></think>（关掉思考），上线也必须一样（LoRA 那页坑 3）。两个框架的开关不一样：
THINK_OFF = {
    "vllm": {"chat_template_kwargs": {"enable_thinking": False}},   # 传给 Qwen3 的 chat template
    "ollama": {"reasoning_effort": "none"},                         # Ollama 对 Qwen3 用内置渲染，Modelfile 的 TEMPLATE 不生效
    "none": {},
}


def call(base: str, model: str, alert: str, backend: str = "vllm") -> tuple[str, float]:
    body = {"model": model, "messages": triage.messages(triage.RULES, alert), "temperature": 0, "max_tokens": 24,
            **THINK_OFF[backend]}
    req = urllib.request.Request(base + "/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=600) as r:
        out = json.load(r)
    return out["choices"][0]["message"]["content"].strip(), time.time() - t0


def main():
    base, model = sys.argv[1].rstrip("/"), sys.argv[2]
    conc = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    backend = sys.argv[4] if len(sys.argv) > 4 else "vllm"
    data = triage.eval_set()
    t0 = time.time()
    with ThreadPoolExecutor(conc) as ex:
        res = list(ex.map(lambda d: call(base, model, d["alert"], backend), data))
    wall = time.time() - t0
    sc = [triage.score(o, d) for (o, _), d in zip(res, data)]
    lat = sorted(t for _, t in res)
    row = {k: round(100 * sum(s[k] for s in sc) / len(sc)) for k in ("json", "type", "level", "both")}
    print(f"{base} model={model} 关思考={backend} 并发 {conc}：JSON {row['json']}%  类型 {row['type']}%  级别 {row['level']}%  都对 {row['both']}%  "
          f"总耗时 {wall:.0f}s（{wall / len(data):.2f}s/条）  单条延迟 P50 {statistics.median(lat):.1f}s  最慢 {lat[-1]:.1f}s")
    print("样例：", [o for o, _ in res[:3]])


if __name__ == "__main__":
    main()
