#!/usr/bin/env bash
# 在 NAS 上备份 Mailu 关键数据目录（不含巨大 mail 原文时可按需裁剪）
set -euo pipefail

MAILU_ROOT="${MAILU_ROOT:-/mailu}"
DEST_DIR="${BACKUP_DIR:-/mailu/backups}"
KEEP_DAYS="${KEEP_DAYS:-7}"
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
ARCHIVE="$DEST_DIR/mailu-data-${STAMP}.tar.gz"

mkdir -p "$DEST_DIR"
# 备份配置 + 数据 + DKIM；mail 原文体积大，默认包含；可设 SKIP_MAIL=1 跳过
INCLUDE=(data dkim mailu.env docker-compose.yml overrides)
if [[ "${SKIP_MAIL:-0}" != "1" ]]; then
  INCLUDE+=(mail)
fi

cd "$MAILU_ROOT"
tar -czf "$ARCHIVE" "${INCLUDE[@]}" 2>/dev/null || tar -czf "$ARCHIVE" data dkim mailu.env
ln -sfn "$(basename "$ARCHIVE")" "$DEST_DIR/mailu-data-latest.tar.gz"
find "$DEST_DIR" -name 'mailu-data-*.tar.gz' -mtime +"$KEEP_DAYS" -delete
echo "backed up → $ARCHIVE"
du -h "$ARCHIVE"
