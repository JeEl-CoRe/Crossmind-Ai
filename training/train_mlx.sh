#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false

UV_BIN="${UV_BIN:-$(command -v uv || echo "$HOME/.local/bin/uv")}"

CONFIG="${1:-training/lora_config_v2.yaml}"

echo "=== Starting FOR07 LoRA fine-tuning ($CONFIG) on Apple MLX ==="
"$UV_BIN" run --offline python -m mlx_lm lora --config "$CONFIG"
echo "=== Training complete ($CONFIG) ==="
