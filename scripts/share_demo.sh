#!/usr/bin/env bash
# $0 Hackathon Judge Hosting Launcher:
# Keeps Mac awake (caffeinate), runs Crossmind AI locally (MLX for07-v2 + FastAPI + Next.js),
# and exposes ONLY Next.js (:3000) via a free Cloudflare Quick Tunnel (same-origin /api proxy).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

CLOUDFLARED="${CLOUDFLARED:-$(command -v cloudflared || echo "$HOME/.local/bin/cloudflared")}"
if [ ! -x "$CLOUDFLARED" ]; then
  echo "Error: cloudflared not found at $CLOUDFLARED." >&2
  exit 1
fi

PIDS=()
cleanup() {
  echo ""
  echo "Closing public Cloudflare tunnel and stopping Crossmind AI services..."
  for pid in "${PIDS[@]:-}"; do
    kill "$pid" 2>/dev/null || true
  done
  wait 2>/dev/null || true
}
trap cleanup INT TERM EXIT

# Keep Mac awake while judges test the live link
caffeinate -dimsu &
PIDS+=($!)

# Start local MLX + FastAPI + Next.js stack
"$ROOT/scripts/run_local.sh" &
PIDS+=($!)

echo "Waiting for local Next.js server on http://127.0.0.1:3000 ..."
for _ in $(seq 1 40); do
  if curl -fsS http://127.0.0.1:3000 >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

echo "Starting free Cloudflare Quick Tunnel (exposing ONLY port 3000)..."
"$CLOUDFLARED" tunnel --no-autoupdate --url http://127.0.0.1:3000 &
PIDS+=($!)

wait
