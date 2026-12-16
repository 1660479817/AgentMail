#!/usr/bin/env bash
# Cut over mail-api persistence from Huawei (mail-hw) to NAS (cs-nas-knot).
# Prerequisites: deploy-mail-api-nas.sh already synced code + venv.
set -euo pipefail

HW="${DEPLOY_HOST:-mail-hw}"
NAS="${DEPLOY_NAS_HOST:-cs-nas-knot}"
STAMP=$(date +%Y%m%d%H%M%S)

echo "==> [1/7] stop Huawei mail-api (freeze writes)"
ssh -o BatchMode=yes "$HW" 'sudo systemctl stop mail-api; sleep 1; systemctl is-active mail-api || echo stopped'

echo "==> [2/7] rsync DB + attachments + admin.db Huawei → NAS (via local)"
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
ssh -o BatchMode=yes "$NAS" 'mkdir -p /opt/mail-api/attachments /opt/mail-admin-api'
rsync -az "$HW:/opt/mail-api/mail_api.db" "$STAGE/mail_api.db"
rsync -az --delete "$HW:/opt/mail-api/attachments/" "$STAGE/attachments/"
rsync -az "$HW:/opt/mail-api/.bootstrap_api_key" "$STAGE/.bootstrap_api_key" 2>/dev/null || true
rsync -az "$HW:/opt/mail-admin-api/admin.db" "$STAGE/admin.db" 2>/dev/null || true
rsync -az "$HW:/opt/mail-admin-api/.env" "$STAGE/admin.env" 2>/dev/null || true
rsync -az "$STAGE/mail_api.db" "$NAS:/opt/mail-api/mail_api.db"
rsync -az --delete "$STAGE/attachments/" "$NAS:/opt/mail-api/attachments/"
[[ -f "$STAGE/.bootstrap_api_key" ]] && rsync -az "$STAGE/.bootstrap_api_key" "$NAS:/opt/mail-api/.bootstrap_api_key" || true
[[ -f "$STAGE/admin.db" ]] && rsync -az "$STAGE/admin.db" "$NAS:/opt/mail-admin-api/admin.db" || true
[[ -f "$STAGE/admin.env" ]] && rsync -az "$STAGE/admin.env" "$NAS:/opt/mail-admin-api/.env" || true
rm -rf "$STAGE"
trap - EXIT

echo "==> [3/7] point agentmail.llmworld.net → 192.168.3.22 on NAS; rewrite .env"
ssh -o BatchMode=yes "$NAS" 'bash -s' <<'REMOTE'
set -euo pipefail
# Prefer LAN Mailu (TLS name stays agentmail.llmworld.net)
if grep -qE '[[:space:]]mail\.llmworld\.net([[:space:]]|$)' /etc/hosts; then
  sudo sed -i -E 's/^[0-9.]+[[:space:]]+mail\.llmworld\.net.*/192.168.3.22 agentmail.llmworld.net/' /etc/hosts
else
  echo '192.168.3.22 agentmail.llmworld.net' | sudo tee -a /etc/hosts >/dev/null
fi
getent hosts agentmail.llmworld.net
REMOTE

TMPENV=$(mktemp)
scp -q "$HW:/opt/mail-api/.env" "$TMPENV"
python3 - <<PY
import re
src = "$TMPENV"
text = open(src).read()
repls = [
    (r'^MAILU_API_BASE=.*', 'MAILU_API_BASE=https://agentmail.llmworld.net/api/v1'),
    (r'^SMTP_HOST=.*', 'SMTP_HOST=agentmail.llmworld.net'),
    (r'^SMTP_PORT=.*', 'SMTP_PORT=587'),
    (r'^IMAP_HOST=.*', 'IMAP_HOST=agentmail.llmworld.net'),
    (r'^MAIL_API_DIR=.*', 'MAIL_API_DIR=/opt/mail-api'),
    (r'^LEGACY_ADMIN_DB=.*', 'LEGACY_ADMIN_DB=/opt/mail-admin-api/admin.db'),
    (r'^LEGACY_ADMIN_DIR=.*', 'LEGACY_ADMIN_DIR=/opt/mail-admin-api'),
    (r'^MOUNT_LEGACY_ADMIN=.*', None),  # drop obsolete flag
]
lines, seen = [], set()
for line in text.splitlines():
    if not line.strip() or line.lstrip().startswith('#'):
        lines.append(line)
        continue
    key = line.split('=', 1)[0]
    drop = False
    for pat, val in repls:
        if re.match(pat, line):
            if val is None:
                drop = True
            else:
                line = val
            break
    if drop or key in seen:
        continue
    seen.add(key)
    lines.append(line)
extra = {
    'INBOUND_SYNC_ENABLED': '1',
    'IMAP_PORT': '993',
    'IMAP_SSL': '1',
    'PUBLIC_BASE_URL': 'https://agentmail.llmworld.net',
    'MAIL_DOMAIN': 'llmworld.net',
    'V1_SHIM_ENABLED': '1',
    'LEGACY_ADMIN_DB': '/opt/mail-admin-api/admin.db',
}
for k, v in extra.items():
    if k not in seen:
        lines.append(f'{k}={v}')
open(src, 'w').write('\n'.join(lines) + '\n')
print('rewrote env for NAS')
PY
scp -q "$TMPENV" "$NAS:/opt/mail-api/.env"
ssh -o BatchMode=yes "$NAS" 'chmod 600 /opt/mail-api/.env'
rm -f "$TMPENV"
ssh -o BatchMode=yes "$NAS" 'bash -s' <<'REMOTE'
set -euo pipefail
if [[ -f /opt/mail-admin-api/.env ]]; then
  sed -i \
    -e 's|^MAILU_API_BASE=.*|MAILU_API_BASE=https://agentmail.llmworld.net/api/v1|' \
    -e 's|^SMTP_HOST=.*|SMTP_HOST=agentmail.llmworld.net|' \
    -e 's|^SMTP_PORT=.*|SMTP_PORT=587|' \
    /opt/mail-admin-api/.env
  chmod 600 /opt/mail-admin-api/.env
fi
REMOTE

echo "==> [4/7] install NAS systemd unit (bind 0.0.0.0:8091) + start"
ssh -o BatchMode=yes "$NAS" 'bash -s' <<'REMOTE'
set -euo pipefail
cat >/tmp/mail-api.service <<'UNIT'
[Unit]
Description=llmworld AgentMail-compatible mail-api on NAS (control plane + projection DB)
After=network.target docker.service
Wants=docker.service

[Service]
Type=simple
User=perfxlab
Group=perfxlab
WorkingDirectory=/opt/mail-api
Environment=MAIL_API_DIR=/opt/mail-api
Environment=MAIL_API_DB=/opt/mail-api/mail_api.db
Environment=MAIL_API_SPECS=/opt/mail-api/specs
Environment=LEGACY_ADMIN_DB=/opt/mail-admin-api/admin.db
Environment=V1_SHIM_ENABLED=1
EnvironmentFile=-/opt/mail-api/.env
ExecStart=/opt/mail-api/venv/bin/uvicorn main:app --host 0.0.0.0 --port 8091 --proxy-headers
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT
sudo install -m 644 /tmp/mail-api.service /etc/systemd/system/mail-api.service
sudo systemctl daemon-reload
sudo systemctl enable mail-api
sudo systemctl restart mail-api
sleep 2
systemctl --no-pager --full status mail-api | head -25
curl -fsS http://127.0.0.1:8091/health; echo
curl -fsS http://127.0.0.1:8091/compat/status | head -c 300; echo
REMOTE

echo "==> [5/7] extend reverse tunnel: Huawei :18091 → NAS :8091"
ssh -o BatchMode=yes "$NAS" 'bash -s' <<'REMOTE'
set -euo pipefail
UNIT=/etc/systemd/system/mailu-hw-tunnel.service
sudo cp -a "$UNIT" "/etc/systemd/system/mailu-hw-tunnel.service.bak.$(date +%Y%m%d%H%M%S)"
if grep -q '18091' "$UNIT"; then
  echo "tunnel already has 18091"
else
  sudo sed -i 's|-R 127.0.0.1:18443:192.168.3.22:443|-R 127.0.0.1:18091:127.0.0.1:8091   -R 127.0.0.1:18443:192.168.3.22:443|' "$UNIT"
fi
sudo systemctl daemon-reload
sudo systemctl restart mailu-hw-tunnel
sleep 3
systemctl is-active mailu-hw-tunnel
ss -lntp | grep 8091 || true
REMOTE

echo "==> [6/7] Huawei nginx → 127.0.0.1:18091; archive local DB; mask mail-api"
ssh -o BatchMode=yes "$HW" "bash -s" <<REMOTE
set -euo pipefail
SITE=/etc/nginx/sites-available/mail-api
sudo cp -a "\$SITE" "\$SITE.bak.$STAMP"
sudo sed -i 's|http://127.0.0.1:8091|http://127.0.0.1:18091|g' "\$SITE"
if [[ -f /etc/nginx/sites-enabled/mail-api ]] && [[ ! -L /etc/nginx/sites-enabled/mail-api ]]; then
  sudo cp -a "\$SITE" /etc/nginx/sites-enabled/mail-api
fi
sudo nginx -t
sudo systemctl reload nginx

sudo mkdir -p /opt/mail-api-archive-$STAMP
sudo mv /opt/mail-api/mail_api.db /opt/mail-api-archive-$STAMP/ 2>/dev/null || true
if [[ -d /opt/mail-api/attachments ]]; then
  sudo mv /opt/mail-api/attachments /opt/mail-api-archive-$STAMP/ 2>/dev/null || true
fi
sudo mkdir -p /opt/mail-api/attachments
sudo systemctl disable mail-api 2>/dev/null || true
# mask: replace real unit file with /dev/null symlink (mask fails if file exists)
if [[ -f /etc/systemd/system/mail-api.service ]] && [[ ! -L /etc/systemd/system/mail-api.service ]]; then
  sudo mv /etc/systemd/system/mail-api.service "/etc/systemd/system/mail-api.service.disabled-$STAMP"
fi
sudo ln -sfn /dev/null /etc/systemd/system/mail-api.service
sudo systemctl daemon-reload
echo "Huawei mail-api masked; nginx → :18091"

sleep 2
curl -fsS --max-time 10 http://127.0.0.1:18091/health; echo
REMOTE

echo "==> [7/7] LAN auth URL for Mailu admin + sync INTERNAL_AUTH_SECRET"
ssh -o BatchMode=yes "$NAS" 'bash -s' <<'REMOTE'
set -euo pipefail
ENVF=/mailu/mailu.env
if [[ -f "$ENVF" ]] && grep -q '^LLMWORLD_AUTH_URL=' "$ENVF"; then
  sudo cp -a "$ENVF" "$ENVF.bak.authurl"
  sudo sed -i 's|^LLMWORLD_AUTH_URL=.*|LLMWORLD_AUTH_URL=http://192.168.3.22:8091/internal/auth/imap|' "$ENVF"
  cd /mailu
  if sudo docker compose version >/dev/null 2>&1; then
    sudo docker compose up -d admin
  else
    sudo docker-compose up -d admin
  fi
fi
SECRET=$(sudo cat /mailu/llmworld-auth.secret 2>/dev/null || true)
if [[ -n "$SECRET" ]]; then
  if grep -q '^INTERNAL_AUTH_SECRET=' /opt/mail-api/.env; then
    sed -i "s|^INTERNAL_AUTH_SECRET=.*|INTERNAL_AUTH_SECRET=$SECRET|" /opt/mail-api/.env
  else
    echo "INTERNAL_AUTH_SECRET=$SECRET" >> /opt/mail-api/.env
  fi
  sudo systemctl restart mail-api
  sleep 2
fi
curl -fsS http://127.0.0.1:8091/health; echo
REMOTE

echo "==> public smoke"
curl -fsS --max-time 15 https://agentmail.llmworld.net/health; echo
curl -fsS --max-time 15 https://agentmail.llmworld.net/compat/status | head -c 400; echo
curl -fsS --max-time 15 https://agentmail.llmworld.net/v0/extensions/llmworld/ops/health; echo

echo "CUTOVER DONE $STAMP"
