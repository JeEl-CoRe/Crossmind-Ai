#!/usr/bin/env bash
# One-command offline local launcher for Apple Silicon (MLX for07-v2 + FastAPI + Next.js).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export ANONYMIZED_TELEMETRY=False
export TOKENIZERS_PARALLELISM=false
export NEXT_TELEMETRY_DISABLED=1

PYTHON_BIN="$ROOT/.venv/bin/python"
if [ ! -x "$PYTHON_BIN" ]; then
  echo "Error: $PYTHON_BIN not found. Run 'uv sync --python 3.12' first." >&2
  exit 1
fi

MODEL_DIR="$ROOT/models/mlx-community__Qwen2.5-7B-Instruct-4bit"
ADAPTER_DIR="${1:-$ROOT/training/adapters/for07-v2}"
export LLM_MODEL="$MODEL_DIR"

PIDS=()
cleanup() {
  echo ""
  echo "Stopping Contradiction Hunter services..."
  for pid in "${PIDS[@]:-}"; do
    kill "$pid" 2>/dev/null || true
  done
  wait 2>/dev/null || true
}
trap cleanup INT TERM EXIT

echo "[1/3] Starting local MLX LLM server (for07-v2) on http://127.0.0.1:8080/v1 ..."
"$PYTHON_BIN" -m mlx_lm server --model "$MODEL_DIR" --adapter-path "$ADAPTER_DIR" --port 8080 &
PIDS+=($!)

echo "[2/3] Starting FastAPI forensic backend on http://127.0.0.1:8000 ..."
"$PYTHON_BIN" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 &
PIDS+=($!)

echo "[3/3] Starting Next.js Detective Workbench on http://127.0.0.1:3000 ..."
(cd "$ROOT/frontend" && npm run dev) &
PIDS+=($!)

echo ""
echo "=================================================================="
echo "  Contradiction Hunter (FOR07) is running locally at \$0 API cost"
echo "  Detective Workbench : http://localhost:3000"
echo "  FastAPI Swagger UI  : http://127.0.0.1:8000/docs"
echo "  Local MLX LLM API   : http://127.0.0.1:8080/v1"
echo "  Dev Logins          : detective1 / detective123"
echo "                        supervisor1 / supervisor123 (audit log)"
echo "  Press Ctrl+C to stop all services."
echo "=================================================================="

wait
