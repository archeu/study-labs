# 部署开源模型：vLLM、Ollama

对应页面：[部署开源模型：vLLM、Ollama](https://study.ainiya.de/agent/serve-open-models.html)

把 LoRA 那页训出来的分诊模型起成两个 OpenAI 兼容的推理服务（Ollama、vLLM），用同一个脚本在两个服务上跑 48 条评测集。

| 文件 | 做什么 |
|---|---|
| `merge.py` | 把 LoRA 合并回底座，存成普通的 Hugging Face 模型目录 `data/merged`（bf16） |
| `Modelfile` | Ollama 的模型定义：FROM 指 GGUF；注释里写了为什么不写 TEMPLATE |
| `eval_api.py` | 纯标准库：urllib 发 `/v1/chat/completions`，线程池控制并发，算准确率、吞吐、P50 延迟 |

## 怎么跑

```bash
cd agent
uv run python serve-open-models/merge.py train-lora/data/r16-n320/adapter          # 门禁上 SFT 版本胜出（GRPO 那页）
git clone --depth 1 https://github.com/ggml-org/llama.cpp ../llama.cpp              # 只用它的转换脚本
PYTHONPATH=../llama.cpp/gguf-py uv run --with sentencepiece python ../llama.cpp/convert_hf_to_gguf.py \
    serve-open-models/data/merged --outtype q8_0 --outfile serve-open-models/data/triage-0.6b-q8_0.gguf

# Ollama（端口 11435，避开机器上已有的 11434）
docker run -d --name s11-ollama -p 127.0.0.1:11435:11434 \
    -v $PWD/serve-open-models:/work:ro -v $PWD/serve-open-models/data:/models:ro ollama/ollama:0.40.6
docker exec s11-ollama ollama create triage-0.6b -f /work/Modelfile
python3 serve-open-models/eval_api.py http://127.0.0.1:11435 triage-0.6b 1 ollama
python3 serve-open-models/eval_api.py http://127.0.0.1:11435 triage-0.6b 1 none     # 故意不关思考
docker rm -f s11-ollama

# vLLM（ARM CPU 镜像；/dev/shm 要调大）
docker run -d --name s11-vllm --shm-size=1g -p 127.0.0.1:8011:8000 -e VLLM_CPU_KVCACHE_SPACE=2 \
    -v $PWD/serve-open-models/data/merged:/models/triage:ro vllm/vllm-openai-cpu:v0.34.0-arm64 \
    /models/triage --served-model-name triage --max-model-len 2048 --dtype float32
python3 serve-open-models/eval_api.py http://127.0.0.1:8011 triage 1 vllm
python3 serve-open-models/eval_api.py http://127.0.0.1:8011 triage 8 vllm
docker rm -f s11-vllm
```

`eval_api.py` 的第 4 个参数是“怎么关掉 Qwen3 的思考”：`vllm` 传 `chat_template_kwargs.enable_thinking=false`，`ollama` 传 `reasoning_effort: "none"`，`none` 什么都不传。

## 预期输出

2026-11-30，2 核 ARM（Neoverse N1）、无 GPU；Ollama 0.40.6，vLLM 0.34.0 ARM CPU 镜像（fp32，KV 池 2 GB）：

```
:11435 triage-0.6b 关思考=none   并发 1：JSON 0%    类型 0%    级别 0%   都对 0%   总耗时 81s（1.68s/条）  P50 1.6s
:11435 triage-0.6b 关思考=ollama 并发 1：JSON 100%  类型 100%  级别 46%  都对 46%  总耗时 54s（1.13s/条）  P50 1.2s
:11435 triage-0.6b 关思考=ollama 并发 4：JSON 100%  类型 100%  级别 46%  都对 46%  总耗时 53s（1.09s/条）  P50 4.4s
:8011  triage      关思考=vllm   并发 1：JSON 100%  类型 100%  级别 46%  都对 46%  总耗时 386s（8.04s/条） P50 8.1s
:8011  triage      关思考=vllm   并发 8：JSON 100%  类型 100%  级别 46%  都对 46%  总耗时 151s（3.14s/条） P50 25.0s
```

- 不关思考时 `content` 是空的，24 个 token 全在 `reasoning` 里。Ollama 0.40.6 对 Qwen3 用内置的渲染，Modelfile 里写 TEMPLATE 不生效（写不写提示词都是 223 token；关掉思考后是 227 token，多出那段空的 `<think></think>`）。
- vLLM 启动约 4 分钟；日志：`CPU KV cache size: 9,344 tokens, Maximum concurrency for 2,048 tokens per request: 4.56x`。
- vLLM 挂 LoRA（`--enable-lora --lora-modules triage=…`）在这个 CPU 镜像上预热时报 `einsum(): subscript b has size 72 … 144`（`vllm/lora/layers/logits_processor.py`），所以改成加载合并后的模型。
- 不加 `--shm-size` 时报 `Insufficient space in /dev/shm … 160 MiB required, 64 MiB free`。

## 练习

先猜结果，再运行。

1. 故意不关思考：`eval_api.py … none` 跑一次，再用 curl 发一条，看 `reasoning` 字段和 `prompt_tokens`。
2. 量化到 Q4_K_M：编译 llama.cpp 的 `llama-quantize`，把 F16 的 GGUF 量化成 Q4_K_M，挂到 Ollama 上评一次，比准确率和每条耗时。
3. 画一条并发曲线：vLLM 并发 1、2、4、8、16 各跑一次，记下吞吐和 P50 延迟，看拐点在哪。
