#!/usr/bin/env bash
# 备份华为 /opt/mail-admin-api/admin.db
set -euo pipefail

SRC="${ADMIN_DB:-/opt/mail-admin-api/admin.db}"
DEST_DIR="${BACKUP_DIR:-/var/backups/llmworld-mail}"
KEEP_DAYS="${KEEP_DAYS:-14}"
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
OUT="$DEST_DIR/admin-${STAMP}.db"

mkdir -p "$DEST_DIR"
if [[ ! -f "$SRC" ]]; then
  echo "missing $SRC" >&2
  exit 1
fi

if command -v sqlite3 >/dev/null 2>&1; then
  sqlite3 "$SRC" ".backup '$OUT'"
else
  python3 - <<PY
import sqlite3
src = sqlite3.connect("$SRC")
dst = sqlite3.connect("$OUT")
src.backup(dst)
dst.close()
src.close()
PY
fi

gzip -f "$OUT"
ln -sfn "admin-${STAMP}.db.gz" "$DEST_DIR/admin-latest.db.gz"
find "$DEST_DIR" -name 'admin-*.db.gz' -mtime +"$KEEP_DAYS" -delete
echo "backed up → $DEST_DIR/admin-${STAMP}.db.gz"
