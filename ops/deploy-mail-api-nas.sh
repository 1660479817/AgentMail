#!/usr/bin/env bash
# Deploy mail-api to NAS. Huawei remains the public gateway.
# admin-api is deprecated; leave existing /opt/mail-admin-api/admin.db for one-shot migrate.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
HOST="${DEPLOY_NAS_HOST:-cs-nas-knot}"
REMOTE_DIR=/opt/mail-api

echo "==> sync mail-api to $HOST:$REMOTE_DIR"
rsync -az --delete \
  --exclude '.venv' \
  --exclude 'venv' \
  --exclude '__pycache__' \
  --exclude '*.db' \
  --exclude '.env' \
  --exclude '.bootstrap_api_key' \
  --exclude 'attachments' \
  "$ROOT/mail-api/" "$HOST:$REMOTE_DIR/"
rsync -az "$ROOT/specs/" "$HOST:$REMOTE_DIR/specs/"

echo "==> remote setup on NAS (uv + CPython 3.12; system 3.14 lacks wheels)"
ssh -o BatchMode=yes "$HOST" "bash -s" <<'REMOTE'
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
sudo mkdir -p /opt/mail-api /opt/mail-api/attachments
sudo chown -R perfxlab:perfxlab /opt/mail-api

cd /opt/mail-api
if [[ ! -x /opt/mail-api/venv/bin/python ]]; then
  uv python install 3.12
  uv venv -p 3.12 venv
fi
uv pip install --python /opt/mail-api/venv/bin/python -r requirements.txt \
  -i https://pypi.tuna.tsinghua.edu.cn/simple
./venv/bin/python -c "import fastapi,uvicorn,httpx; print('deps ok')"

# Unit template; cutover rewrites bind + EnvironmentFile
sed 's/--host 127.0.0.1/--host 0.0.0.0/; s/^User=root/User=perfxlab/' \
  /opt/mail-api/mail-api.service >/tmp/mail-api.service
sudo install -m 644 /tmp/mail-api.service /etc/systemd/system/mail-api.service
sudo systemctl daemon-reload
sudo systemctl enable mail-api
echo "NAS mail-api unit installed (start after .env + DB via cutover)"
REMOTE

echo "DONE nas code sync"
