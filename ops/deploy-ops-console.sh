#!/usr/bin/env bash
# 从开发机：构建上下文同步到华为并启动 Docker + 挂 Nginx /ops/
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REMOTE="${REMOTE:-mail-hw}"
REMOTE_DIR="${REMOTE_DIR:-/opt/llmworld-ops-console}"

# 华为为 amd64；本机若是 arm64 需交叉构建后 docker save 上传
echo "==> build linux/amd64 image"
docker buildx build --platform linux/amd64 -t llmworld-ops-console:latest --load "$ROOT/ops-console"
echo "==> push image to $REMOTE"
docker save llmworld-ops-console:latest | gzip | ssh -o BatchMode=yes "$REMOTE" 'gunzip | docker load'

rsync -az --delete \
  --exclude node_modules --exclude dist --exclude .git \
  "$ROOT/ops-console/" "$REMOTE:$REMOTE_DIR/"

scp -q "$ROOT/ops/nginx-ops.conf" "$REMOTE:/tmp/llmworld-ops.conf"
scp -q "$ROOT/ops/ops-allow.conf.example" "$REMOTE:/tmp/ops-allow.conf.example"

ssh -o BatchMode=yes "$REMOTE" bash -s <<EOF
set -euo pipefail
mkdir -p /opt/llmworld-ops-console /etc/nginx/snippets
if [[ ! -f /etc/nginx/ops-allow.conf ]]; then
  # 首装默认放行全部，避免把自己锁在门外；上线后请改回白名单
  cat >/etc/nginx/ops-allow.conf <<'ALLOW'
allow all;
# 生产请改为 IP 白名单，见 ops-allow.conf.example
ALLOW
fi

cd /opt/llmworld-ops-console
cat > docker-compose.yml <<'YML'
services:
  ops-console:
    image: llmworld-ops-console:latest
    ports:
      - "127.0.0.1:8090:80"
    restart: unless-stopped
YML
docker compose up -d --force-recreate

cp /tmp/llmworld-ops.conf /etc/nginx/snippets/llmworld-ops.conf
python3 - <<'PY'
from pathlib import Path
p = Path("/etc/nginx/sites-enabled/mail-api")
text = p.read_text()
inc = "    include /etc/nginx/snippets/llmworld-ops.conf;\n"
if "llmworld-ops.conf" in text:
    print("nginx already included")
else:
    marker = "    location ^~ /v1/admin"
    if marker not in text:
        raise SystemExit("cannot find insertion point in mail-api")
    p.write_text(text.replace(marker, inc + marker, 1))
    print("nginx include inserted")
PY
nginx -t
systemctl reload nginx
echo "ops console: https://mail.llmworld.net/ops/"
curl -sS -o /dev/null -w "local:%{http_code}\n" http://127.0.0.1:8090/
curl -skS -o /dev/null -w "public:%{http_code}\n" https://127.0.0.1/ops/ -H 'Host: mail.llmworld.net'
EOF
