#!/usr/bin/env bash
# 华为边缘健康检查：服务 / 磁盘 / 证书 / 关键端口
set -euo pipefail

ALERT_TO="${ALERT_TO:-admin@llmworld.net}"
HOST="$(hostname -s)"
WARN=0
MSG=""

note() { MSG+="$1"$'\n'; true; }

# mail-api runs on NAS; Huawei only needs postfix + nginx (+ tunnel :18091)
for svc in postfix nginx; do
  if systemctl is-active --quiet "$svc" 2>/dev/null; then
    note "OK  service $svc"
  else
    WARN=1
    note "FAIL service $svc"
  fi
done
ena=$(systemctl is-enabled mail-api 2>/dev/null || true)
if [[ "$ena" == "masked" ]]; then
  note "OK  mail-api masked (control plane on NAS)"
elif systemctl is-active --quiet mail-api 2>/dev/null; then
  WARN=1
  note "FAIL mail-api should be masked on edge (runs on NAS)"
else
  note "OK  mail-api inactive on edge (enabled=$ena)"
fi
if [[ -f /opt/mail-api/mail_api.db ]]; then
  WARN=1
  note "FAIL unexpected local mail_api.db (edge must not store)"
else
  note "OK  no local mail_api.db"
fi

for svc in mailu-fwd-25 mailu-fwd-465 mailu-fwd-587 mailu-fwd-993 mailu-fwd-995; do
  if systemctl is-active --quiet "$svc" 2>/dev/null; then
    note "OK  $svc"
  else
    WARN=1
    note "FAIL $svc"
  fi
done

USAGE=$(df -P / | awk 'NR==2 {gsub(/%/,"",$5); print $5}')
if [[ "$USAGE" -ge 85 ]]; then
  WARN=1
  note "FAIL disk / ${USAGE}%"
else
  note "OK  disk / ${USAGE}%"
fi

CERT="${TLS_CERT:-/etc/letsencrypt/live/agentmail.llmworld.net/fullchain.pem}"
if [[ -f "$CERT" ]]; then
  END=$(openssl x509 -enddate -noout -in "$CERT" | cut -d= -f2)
  END_EPOCH=$(date -d "$END" +%s 2>/dev/null || date -j -f "%b %d %T %Y %Z" "$END" +%s)
  NOW=$(date +%s)
  DAYS=$(( (END_EPOCH - NOW) / 86400 ))
  if [[ "$DAYS" -lt 14 ]]; then
    WARN=1
    note "FAIL cert expires in ${DAYS}d ($END)"
  else
    note "OK  cert ${DAYS}d left"
  fi
else
  WARN=1
  note "FAIL cert missing $CERT"
fi

for url in \
  http://127.0.0.1:18091/health \
  http://127.0.0.1:18091/compat/status \
  http://127.0.0.1:18091/v0/extensions/llmworld/ops/health
do
  if curl -fsS --max-time 5 "$url" >/dev/null; then
    note "OK  $url"
  else
    WARN=1
    note "FAIL $url"
  fi
done

if curl -fkS --max-time 8 https://127.0.0.1:18443/api/v1/ >/dev/null 2>&1 \
  || curl -fkS --max-time 8 -o /dev/null -w '' https://127.0.0.1:18443/admin/ 2>/dev/null; then
  note "OK  mailu tunnel :18443"
else
  WARN=1
  note "FAIL mailu tunnel :18443"
fi

echo "=== $HOST health $(date -Is) warn=$WARN ==="
echo "$MSG"

if [[ "$WARN" -ne 0 ]]; then
  if command -v mail >/dev/null 2>&1; then
    printf '%s\n' "$MSG" | mail -s "[llmworld] health FAIL on $HOST" "$ALERT_TO" || true
  fi
  exit 1
fi
exit 0
