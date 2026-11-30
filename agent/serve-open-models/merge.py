"""把 LoRA 合并回底座，存成一个普通的 Hugging Face 模型目录（Ollama 要先转 GGUF，vLLM 可以不合并直接挂 LoRA）。

uv run python serve-open-models/merge.py train-lora/data/r16-n320/adapter   # 门禁上 SFT 版本胜出（GRPO 那页）
写到 serve-open-models/data/merged/
"""
import sys
from pathlib import Path

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

HERE = Path(__file__).resolve().parent
BASE = "Qwen/Qwen3-0.6B"


def main():
    adapter = Path(sys.argv[1]).resolve()
    out = HERE / "data" / "merged"
    tok = AutoTokenizer.from_pretrained(BASE)
    base = AutoModelForCausalLM.from_pretrained(BASE, dtype=torch.float32)
    merged = PeftModel.from_pretrained(base, str(adapter)).merge_and_unload()   # W ← W + (α/r)·B·A，LoRA 层消失
    merged.to(torch.bfloat16).save_pretrained(out)
    tok.save_pretrained(out)
    size = sum(f.stat().st_size for f in out.rglob("*.safetensors"))
    print(f"合并完成：{out}，权重 {size / 1e9:.2f} GB（bf16）；LoRA 文件 "
          f"{sum(f.stat().st_size for f in adapter.rglob('*.safetensors')) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
