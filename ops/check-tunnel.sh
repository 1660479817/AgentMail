#!/usr/bin/env bash
# 在 NAS 上检查 mailu-hw-tunnel 与 Mailu 容器
set -euo pipefail

FAIL=0
note() { echo "$1"; if [[ "$1" == FAIL* ]]; then FAIL=1; fi; }

if systemctl is-active --quiet mailu-hw-tunnel; then
  note "OK  mailu-hw-tunnel"
else
  note "FAIL mailu-hw-tunnel"
fi

cd /mailu
RUNNING=$(docker compose --env-file mailu.env ps -q 2>/dev/null | wc -l | tr -d ' ')
if [[ "${RUNNING:-0}" -gt 0 ]]; then
  note "OK  mailu containers ($RUNNING)"
  docker compose --env-file mailu.env ps 2>/dev/null | head -20 || true
else
  note "FAIL mailu containers"
fi

# 本地 front HTTPS
if curl -fkS --max-time 5 -o /dev/null https://127.0.0.1/admin/ 2>/dev/null \
  || curl -fkS --max-time 5 -o /dev/null https://192.168.3.22/admin/ 2>/dev/null; then
  note "OK  mailu front https"
else
  note "WARN mailu front https probe skipped/failed"
fi

exit "$FAIL"
