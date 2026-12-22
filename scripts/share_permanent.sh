#!/usr/bin/env bash
# $0 Permanent-URL Self-Hosting Launcher (ngrok Static Domain):
# Keeps Mac awake (caffeinate), runs Crossmind AI locally (MLX for07-v2 + FastAPI + Next.js),
# and exposes ONLY Next.js (:3000) on your permanent ngrok static domain (never changes on restart).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# Load NGROK_DOMAIN / NGROK_AUTHTOKEN from .env if present
if [ -f "$ROOT/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  source "$ROOT/.env"
  set +a
fi

NGROK="${NGROK:-$(command -v ngrok || echo "$HOME/.local/bin/ngrok")}"
if [ ! -x "$NGROK" ]; then
  echo "Error: ngrok not found at $NGROK." >&2
  exit 1
fi

NGROK_DOMAIN="${1:-${NGROK_DOMAIN:-}}"
if [ -z "$NGROK_DOMAIN" ]; then
  echo "Error: Set NGROK_DOMAIN in .env (e.g. NGROK_DOMAIN=your-name.ngrok-free.app) or pass it as an argument." >&2
  exit 1
fi

# Strip optional https:// prefix or trailing slash
NGROK_DOMAIN="${NGROK_DOMAIN#https://}"
NGROK_DOMAIN="${NGROK_DOMAIN#http://}"
NGROK_DOMAIN="${NGROK_DOMAIN%/}"

if [ -n "${NGROK_AUTHTOKEN:-}" ]; then
  "$NGROK" config add-authtoken "$NGROK_AUTHTOKEN" >/dev/null
fi

PIDS=()
cleanup() {
  echo ""
  echo "Closing permanent ngrok tunnel and stopping Crossmind AI services..."
  for pid in "${PIDS[@]:-}"; do
    kill "$pid" 2>/dev/null || true
  done
  wait 2>/dev/null || true
}
trap cleanup INT TERM EXIT

# Keep Mac awake while serving the permanent URL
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

echo ""
echo "=================================================================="
echo "  Crossmind AI Permanent URL: https://${NGROK_DOMAIN}"
echo "  (Exposing ONLY Next.js :3000 with same-origin /api proxy)"
echo "=================================================================="
echo ""

"$NGROK" http --url="$NGROK_DOMAIN" --log=stdout 3000 &
PIDS+=($!)

wait
