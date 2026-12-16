#!/usr/bin/env bash
# Local isolated Agent surface tests (no Mailu / no production DB).
# Gate for deploy: must pass before shipping mail-api changes.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

PY="${ROOT}/mail-api/.venv/bin/python"
if [[ ! -x "$PY" ]]; then
  echo "missing mail-api/.venv — create it first"
  exit 2
fi

# Static catalog check first
echo "==> catalog smoke"
"$PY" compat/agent_capabilities_smoke.py

PORT="${ISO_PORT:-18091}"
BASE="http://127.0.0.1:${PORT}"
export ISO_BASE="$BASE"
export ISO_PORT="$PORT"
export MAIL_API_INTERNAL_BASE="$BASE"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"

# Free port if leftover
if command -v lsof >/dev/null 2>&1; then
  if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "==> killing leftover listener on :$PORT"
    lsof -nP -iTCP:"$PORT" -sTCP:LISTEN -t | xargs kill 2>/dev/null || true
    sleep 0.5
  fi
fi

rm -f "$ROOT/compat/iso/.work/last_api_key.txt" "$ROOT/compat/iso/.work/last_email.json"

echo "==> start iso server on :$PORT"
"$PY" -m compat.iso.iso_bootstrap &
SERVER_PID=$!
cleanup() {
  kill "$SERVER_PID" 2>/dev/null || true
  wait "$SERVER_PID" 2>/dev/null || true
}
trap cleanup EXIT

# Wait for health
ok=0
for i in $(seq 1 50); do
  if curl -fsS "$BASE/health" >/dev/null 2>&1; then
    ok=1
    break
  fi
  sleep 0.1
done
if [[ "$ok" != "1" ]]; then
  echo "iso server failed to become healthy"
  exit 1
fi

echo "==> run agent surface tests"
"$PY" compat/iso/test_agent_surface.py
echo "==> ISO OK"
