#!/usr/bin/env bash
# Report bounce/open/reject to mail-api.
# Usage:
#   MESSAGE_ID='abc123' INTERNAL_AUTH_SECRET=... ./report-bounce.sh
#   INTERNAL_AUTH_SECRET=... ./report-bounce.sh /path/to/bounce.eml
set -euo pipefail

BASE="${MAIL_API_BASE:-https://agentmail.llmworld.net}"
SECRET="${INTERNAL_AUTH_SECRET:?set INTERNAL_AUTH_SECRET}"
EVENT="${DELIVERY_EVENT:-bounced}"

MID="${MESSAGE_ID:-}"
if [[ -z "$MID" && "${1:-}" ]]; then
  ORIG=$(grep -i '^Original-Message-ID:' "$1" | head -1 | sed 's/^[^:]*:[[:space:]]*//' | tr -d '\r' || true)
  MID=${ORIG:-$(grep -i '^Message-ID:' "$1" | head -1 | sed 's/^[^:]*:[[:space:]]*//' | tr -d '\r')}
fi
[[ -n "$MID" ]] || { echo "MESSAGE_ID required"; exit 1; }
MID="${MID#"${MID%%[![:space:]]*}"}"
MID="${MID%"${MID##*[![:space:]]}"}"
MID="${MID#<}"
MID="${MID%>}"

curl -fsS -X POST "$BASE/internal/delivery" \
  -H "Content-Type: application/json" \
  -H "X-Internal-Secret: $SECRET" \
  -d "{\"message_id\":\"$MID\",\"event\":\"$EVENT\",\"detail\":{\"source\":\"report-bounce.sh\"}}"
echo
