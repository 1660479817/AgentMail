#!/usr/bin/env bash
# 从开发机：构建主人控制台镜像并部署到华为，挂 Nginx /app/
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REMOTE="${REMOTE:-mail-hw}"
REMOTE_DIR="${REMOTE_DIR:-/opt/llmworld-owner-console}"

# Prefer local buildx; if Docker unavailable, sync prebuilt dist and pull nginx:alpine on edge.
echo "==> ensure local dist"
(cd "$ROOT/owner-console" && npm run build)

rsync -az --delete \
  --exclude node_modules --exclude .git \
  "$ROOT/owner-console/" "$REMOTE:$REMOTE_DIR/"
scp -q "$ROOT/ops/nginx-app.conf" "$REMOTE:/tmp/llmworld-app.conf"

if docker info >/dev/null 2>&1; then
  echo "==> build linux/amd64 image"
  if docker buildx build --platform linux/amd64 -t llmworld-owner-console:latest --load "$ROOT/owner-console"; then
    echo "==> push image to $REMOTE"
    docker save llmworld-owner-console:latest | gzip | ssh -o BatchMode=yes "$REMOTE" 'gunzip | docker load'
    USE_OWN_IMAGE=1
  else
    echo "==> buildx failed; remote will use nginx:1.27-alpine"
    USE_OWN_IMAGE=0
  fi
else
  echo "==> local docker unavailable; remote will use nginx:1.27-alpine"
  USE_OWN_IMAGE=0
fi

ssh -o BatchMode=yes "$REMOTE" bash -s <<EOF
set -euo pipefail
mkdir -p /opt/llmworld-owner-console
cd /opt/llmworld-owner-console
test -f dist/index.html

USE_OWN_IMAGE=${USE_OWN_IMAGE:-0}
if [[ "\$USE_OWN_IMAGE" == "1" ]] && docker image inspect llmworld-owner-console:latest >/dev/null 2>&1; then
  IMG=llmworld-owner-console:latest
else
  IMG=nginx:1.27-alpine
  docker pull "\$IMG"
fi

docker rm -f llmworld-owner-console 2>/dev/null || true
docker run -d --name llmworld-owner-console --restart unless-stopped -p 127.0.0.1:8092:80 "\$IMG"
docker exec llmworld-owner-console sh -c 'rm -rf /usr/share/nginx/html/*'
docker cp dist/. llmworld-owner-console:/usr/share/nginx/html/
docker cp nginx.conf llmworld-owner-console:/etc/nginx/conf.d/default.conf
docker restart llmworld-owner-console
sleep 1

cat > docker-compose.yml <<YML
services:
  owner-console:
    image: \$IMG
    container_name: llmworld-owner-console
    ports:
      - "127.0.0.1:8092:80"
    restart: unless-stopped
YML

cp /tmp/llmworld-app.conf /etc/nginx/snippets/llmworld-app.conf
# Drop legacy ops console nginx include / locations if still present.
rm -f /etc/nginx/snippets/llmworld-ops.conf /etc/nginx/ops-allow.conf
python3 - <<'PY'
from pathlib import Path
import re
p = Path("/etc/nginx/sites-enabled/mail-api")
text = p.read_text()
# Remove ops snippet include and /ops/ location blocks.
text2 = re.sub(
    r"\n[ \t]*include /etc/nginx/snippets/llmworld-ops\.conf;\n?",
    "\n",
    text,
)
text2 = re.sub(
    r"\n[ \t]*location(?:\s+=|\s+\^~)?\s+/ops[^\n]*\{(?:[^{}]|\{[^{}]*\})*\}\n?",
    "\n",
    text2,
    flags=re.M,
)
if text2 != text:
    p.write_text(text2)
    text = text2
    print("nginx ops locations/include removed")

inc = "    include /etc/nginx/snippets/llmworld-app.conf;\n"
if "llmworld-app.conf" in text:
    print("nginx already included")
else:
    for marker in (
        "    location ^~ /v0/",
        "    location /v0/",
    ):
        if marker in text:
            text = text.replace(marker, inc + marker, 1)
            p.write_text(text)
            print("nginx include inserted")
            break
    else:
        raise SystemExit("cannot find insertion point in mail-api")

# 未知路径回首页（不再进 Mailu /admin → /sso/login；也不再强制 /app/）
text = p.read_text()
for old, new in (
    ("    location / { return 302 /admin/; }", "    location / { return 301 /; }"),
    ("    location / { return 301 /app/; }", "    location / { return 301 /; }"),
):
    if old in text:
        text = text.replace(old, new, 1)
        p.write_text(text)
        print(f"catch-all updated → /")
        break
else:
    if "location / { return 301 /; }" in text:
        print("catch-all already → /")
    else:
        print("warn: catch-all marker not found; check sites-enabled/mail-api")
PY
# Stop legacy ops console container if still running.
docker rm -f llmworld-ops-console 2>/dev/null || true
nginx -t
systemctl reload nginx
echo "owner console: https://agentmail.llmworld.net/"
curl -sS -o /dev/null -w "local:%{http_code}\n" http://127.0.0.1:8092/
curl -skS -o /dev/null -w "root:%{http_code}\n" https://127.0.0.1/ -H 'Host: agentmail.llmworld.net'
curl -skS -o /dev/null -w "login:%{http_code}\n" https://127.0.0.1/login -H 'Host: agentmail.llmworld.net'
curl -skS -o /dev/null -w "old_app:%{http_code} redirect:%{redirect_url}\n" https://127.0.0.1/app/ -H 'Host: agentmail.llmworld.net'
EOF
