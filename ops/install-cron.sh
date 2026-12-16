#!/usr/bin/env bash
# 在当前机器安装 cron（华为或 NAS 分别执行）
set -euo pipefail

ROLE="${1:-}"
OPS_DIR="$(cd "$(dirname "$0")" && pwd)"

usage() {
  echo "usage: $0 hw|nas" >&2
  exit 1
}

[[ "$ROLE" == "hw" || "$ROLE" == "nas" ]] || usage

TMP=$(mktemp)
# Drop prior installs: marker comment AND the concrete job scripts (lines lack the marker).
crontab -l 2>/dev/null \
  | grep -v 'llmworld-mail-ops' \
  | grep -vE "$OPS_DIR/(check-health|backup-admin-db|check-dkim|check-tunnel|backup-mailu|cleanup-retention)\\.sh" \
  >"$TMP" || true

if [[ "$ROLE" == "hw" ]]; then
  cat >>"$TMP" <<EOF
# llmworld-mail-ops
15 * * * * $OPS_DIR/check-health.sh >>/var/log/llmworld-health.log 2>&1
20 3 * * * $OPS_DIR/backup-admin-db.sh >>/var/log/llmworld-backup.log 2>&1
25 4 * * * $OPS_DIR/check-dkim.sh >>/var/log/llmworld-dkim.log 2>&1
EOF
else
  LOG_DIR="${HOME:-/tmp}/llmworld-logs"
  mkdir -p "$LOG_DIR"
  cat >>"$TMP" <<EOF
# llmworld-mail-ops
*/15 * * * * $OPS_DIR/check-tunnel.sh >>$LOG_DIR/tunnel.log 2>&1
30 3 * * * SKIP_MAIL=0 $OPS_DIR/backup-mailu.sh >>$LOG_DIR/backup.log 2>&1
20 4 * * * $OPS_DIR/cleanup-retention.sh >>$LOG_DIR/retention.log 2>&1
EOF
fi

crontab "$TMP"
rm -f "$TMP"
echo "installed $ROLE cron"
crontab -l | grep llmworld-mail-ops -A20
