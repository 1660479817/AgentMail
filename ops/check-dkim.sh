#!/usr/bin/env bash
# 检查 llmworld.net DKIM TXT（Mailu + 旧华为）是否可解析
set -euo pipefail

DOMAIN="${DOMAIN:-llmworld.net}"
SELECTORS=("b5c153aad608" "mail")
FAIL=0

for s in "${SELECTORS[@]}"; do
  host="${s}._domainkey.${DOMAIN}"
  out=$(dig +short TXT "$host" @8.8.8.8 | tr -d '"')
  if echo "$out" | grep -q 'v=DKIM1'; then
    echo "OK  $host"
  else
    echo "FAIL $host → ${out:-empty}"
    FAIL=1
  fi
done

# SPF / DMARC 顺带
for host in "$DOMAIN" "_dmarc.$DOMAIN"; do
  out=$(dig +short TXT "$host" @8.8.8.8 | tr -d '"')
  echo "INFO $host → ${out:-empty}"
done

exit "$FAIL"
