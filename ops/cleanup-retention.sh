#!/usr/bin/env bash
# Daily hard-delete: messages past retention + storage fallback eviction.
# Run on NAS (mail-api host). Example cron: 20 4 * * * /opt/llmworld-ops/cleanup-retention.sh
set -euo pipefail
MAIL_API_DIR="${MAIL_API_DIR:-/opt/mail-api}"
cd "$MAIL_API_DIR"
export MAIL_API_DIR
exec ./venv/bin/python -m services.retention
