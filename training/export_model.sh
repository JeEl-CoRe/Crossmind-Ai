#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false

UV_BIN="${UV_BIN:-$(command -v uv || echo "$HOME/.local/bin/uv")}"

BASE_MODEL="models/mlx-community__Qwen2.5-7B-Instruct-4bit"
ADAPTER_PATH="${1:-training/adapters/for07-v2}"
OUT_PATH="${2:-training/fused/for07-v2}"

echo "=== Fusing LoRA adapter $ADAPTER_PATH into $OUT_PATH ==="
"$UV_BIN" run --offline python -m mlx_lm fuse \
  --model "$BASE_MODEL" \
  --adapter-path "$ADAPTER_PATH" \
  --save-path "$OUT_PATH"

cat <<EOF

=== Fused model ready at: $OUT_PATH ===

Serve locally with MLX (OpenAI-compatible API):
  uv run mlx_lm.server --model $OUT_PATH --port 8080

Deploy to Ollama (small police station / single server):
  1. Convert $OUT_PATH to GGUF with llama.cpp (convert_hf_to_gguf.py)
  2. Create a Modelfile: FROM ./for07-v1.gguf
  3. Run: ollama create contradiction-hunter:for07-v1 -f Modelfile

Deploy to vLLM (agency-wide GPU server):
  Fuse from the full-precision base weights with --dequantize and serve via:
  vllm serve ./for07-v1-fp16 --served-model-name contradiction-hunter
EOF
