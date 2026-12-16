# llmworld 邮件 · 运维手册

> 给部署/值班看。当前阶段重心是**邮局 + AgentPost 全量兼容控制面**（见 [README.md](./README.md)、[API.md](./API.md)）。  
> 本文不含密码；密钥只在服务器 `.env` 里。

---

## 1. 线上长什么样

两台机器，一条隧道：

| 角色 | 机器 | 访问 | 跑什么 |
|------|------|------|--------|
| 边缘 / 公网入口 | 华为云 `agentmail.llmworld.net`（`124.71.187.67`） | SSH：`mail-hw` | Nginx、TLS、Postfix 中继、运营台容器、到 NAS 的端口隧道；**无业务存储** |
| 邮局 + 控制面 | NAS `192.168.3.22` | SSH：`cs-nas-knot`（外出用 `cs-nas-remote`） | Mailu + `mail-api` + SQLite/附件 |

```
Internet
   │
   ▼
华为 Nginx
   ├─ /v0 /v1 /specs /compat /health /internal /t  →  127.0.0.1:18091  （隧道 → NAS mail-api :8091）
   ├─ /ops                                         →  运营台 :8090（前端仍在华为）
   ├─ /app                                         →  主人控制台 :8092（前端仍在华为）
   └─ /admin /api + 邮件端口 25/465/587/993/...     →  隧道 → NAS Mailu
                                                              │
NAS mail-api 发信 SMTP / IMAP sync（本机 agentmail.llmworld.net→192.168.3.22）┤
Mailu 出站 RELAY ──► 华为 Postfix :2525 ──► 互联网
```

| 组件 | 路径 / 单元 | 作用 |
|------|-------------|------|
| mail-api | **NAS** `/opt/mail-api` · `systemctl status mail-api` | 控制面 API + 唯一业务库 `mail_api.db`（表结构见 [DATABASE.md](./DATABASE.md)）+ 入站同步 + **只读 ops** |
| admin-api / admin.db | **已退役** | 启动时若仍存在 `admin.db` 会一次性迁入；迁完可备份删除 |
| 运营台 | 华为 Docker `llmworld-ops-console` · `:8090` | `https://agentmail.llmworld.net/ops/`（总览 / 组织 / Inbox / API Keys；API 打 NAS `/v0/.../ops`） |
| 主人控制台 | 华为 Docker `llmworld-owner-console` · `:8092` | `https://agentmail.llmworld.net/`（OTP 登录 / Claim / 邮箱·Key·联系人；API 打 `/v0/.../owner`） |
| Mailu | NAS `/mailu` · `docker compose --env-file mailu.env` | 真实邮件收发与存储 |
| 华为 mail-api | **已 mask**；旧库归档在 `/opt/mail-api-archive-*` | 勿再启用写路径 |
| 运维脚本 | `/opt/llmworld-ops` | 健康检查、备份、退信上报 |

DNS（A/MX/PTR/SPF/DKIM/DMARC）见 [dkim-dns-update.txt](./dkim-dns-update.txt)。Webmail 已关（`WEBMAIL=none`）。

---

## 2. 日常命令

### 华为边缘（入口）

```bash
ssh mail-hw
# mail-api 已 mask；探隧道后的 NAS 控制面
curl -fsS http://127.0.0.1:18091/health
curl -fsS http://127.0.0.1:18091/compat/status | python3 -m json.tool | head
ss -lntp | grep 18091
/opt/llmworld-ops/check-health.sh
# 确认无业务库回潮
ls /opt/mail-api/mail_api.db 2>/dev/null || echo "no local DB (ok)"
```

### NAS 邮局 + mail-api

```bash
ssh cs-nas-knot   # 或 cs-nas-remote
systemctl status mail-api
journalctl -u mail-api -f
curl -fsS http://127.0.0.1:8091/health
cd /mailu
docker compose --env-file mailu.env ps
docker compose --env-file mailu.env logs -f front smtp imap --tail=100
systemctl status mailu-hw-tunnel   # 含 -R 18091→8091
```

### 部署 mail-api（开发机 → NAS）

```bash
./ops/deploy-mail-api-nas.sh      # 同步代码 + uv/venv 到 NAS
# 首次/迁库切流：./ops/cutover-mail-api-to-nas.sh
# 旧脚本 deploy-mail-api.sh 仍指向华为，生产勿用（单元已 mask）
```

### 部署运营台

本机 Docker 可用时：`./ops/deploy-ops-console.sh`。  
若镜像拉不下来：本机 `npm run build`，把 `ops-console/dist/` 同步到服务器后 `docker cp` 进现有容器（见上次排障经验）。

运营台为**只读**：登录粘贴平台无限制 API Key；数据来自 NAS `mail_api.db`（`/ops/health` 应返回 `mode=v0-store`）。开户不走运营台，走 AgentPost `/v0/agent/*`。

改 ops API：改仓库 `mail-api/routers/ops.py` → `./ops/deploy-mail-api-nas.sh` → `ssh cs-nas-knot 'sudo systemctl restart mail-api'`。  
`OPS_ORG_IDS`（逗号分隔）控制哪些组织的无限制 Key 可进运营台；默认 `DEFAULT_ORG_ID` / `org_llmworld`。

### 部署主人控制台

```bash
./ops/deploy-owner-console.sh   # 构建 amd64 镜像 → 华为 :8092 + Nginx /app/
```

- 前端仓库：`owner-console/`；Nginx 片段：`ops/nginx-app.conf`。  
- 登录：外部邮箱 OTP（`SMTP_*` / `MAIL_FROM` 发系统信）；频控见 `owner_otp_rate`（60s / 日 10）。OTP 成功后绑定本机 `device_token`（约 90 天），退出后可一键登录。  
- 改 owner API：`mail-api/routers/owner.py` + `services/owner_*.py` → 部署 mail-api 并 `systemctl restart mail-api`。  
- 开通/换钥邮件在正文中直接下发 API Key（无 claim 链接）。旧 `/app/claim/{token}` 路由仅兼容历史邮件。

---

## 3. 关键配置（NAS `/opt/mail-api/.env`）

模板：[mail-api/.env.example](./mail-api/.env.example)。

| 变量 | 含义 |
|------|------|
| `MAILU_API_BASE` / `TOKEN` / `HOST` | 本机 Mailu Admin API（`https://agentmail.llmworld.net/api/v1`；NAS `/etc/hosts` 指 `192.168.3.22`） |
| `SMTP_HOST` / `PORT` | 本机提交：`agentmail.llmworld.net:587` |
| `SMTP_USER` / `PASS` / `MAIL_FROM` | **仅系统信**（OTP 等）；Agent 发信用该 inbox 自身密码登录，不可用 admin 代发任意 From |
| `INBOUND_SYNC_ENABLED` | 是否开 IMAP 入站同步（默认开） |
| `IMAP_HOST` / `PORT` | 本机拉信：`agentmail.llmworld.net:993` |
| `INTERNAL_AUTH_SECRET` | `/internal/*` 与 Mailu `llmworld-auth.secret` 一致 |
| `LEGACY_ADMIN_DB` | 可选；一次性迁库源路径（默认 `/opt/mail-admin-api/admin.db`） |
| `OPS_ORG_IDS` | 允许进运营台的组织 ID（逗号分隔；默认含 `org_llmworld`） |
| `V1_SHIM_ENABLED` | 旧 `/v1/send` 等 shim |
| `RETENTION_CLEANUP_ENABLED` | 进程内日清开关（默认开） |
| `RETENTION_CLEANUP_INTERVAL_SEC` | 进程内兜底间隔（生产 **86400**） |
| `AT_REST_KEY` | 落盘加密密钥（`openssl rand -base64 32`）；**勿提交 git** |
| `AT_REST_ENCRYPTION` | `1` 开启（有 Key 时也可自动开）；`0` 强制关 |

改完：`ssh cs-nas-knot 'sudo systemctl restart mail-api'`。

Mailu：`LLMWORLD_AUTH_URL=http://192.168.3.22:8091/internal/auth/imap`（局域网回调，不绕公网）。  
`AUTH_RATELIMIT_IP` 过小会导致 API 开户 429（当前已调到 `1000/hour` 量级）。

### 保留清理与落盘加密（生产已启用）

**清理三层：**

1. **写时腾位**：发信/入站前 `ensure_storage_room`——超 `storage_quota_bytes` 则删最旧、保最新。  
2. **读过滤**：超过 `message_retention_days`（7）的消息/线程 API 不可见。  
3. **日清硬删**：NAS cron `20 4 * * * /opt/llmworld-ops/cleanup-retention.sh` + mail-api 进程内每日兜底。

**日配额时区：** 日发信 / 日新收件人 / 日积分桶键为 `Asia/Shanghai` 日历日，**北京时间 0 点**重置（`timeutil.quota_day`）。

**落盘加密（plain / `enc:v1`）：** `AT_REST_KEY` 已在 NAS `/opt/mail-api/.env` 配置；服务端 AES-GCM，正文/附件密文落盘，进程持钥可解密。主题/预览/地址仍明文。  
密钥备份（权限 600，勿进仓库）：NAS `/opt/mail-api/.at_rest_key.backup`、`/home/perfxlab/llmworld-secrets/mail-api-AT_REST_KEY.txt`；开发机 `Perfxlab/.secrets/mail-api-AT_REST_KEY.txt`。丢密钥则密文不可恢复。

**端侧 e2e（`enc:v2`）：** 表 `crypto_keys` 只存公钥；私钥在 Agent 本机（如 `~/.llmworld/keys/`）。服务端对 `enc:v2:` 透传，**不要**用 `AT_REST_KEY` 去解。控制台只能看到「e2e 密文」提示，不能预览正文。

改档：`PATCH /v0/extensions/llmworld/ops/organizations/{id}/plan`（见 [API.md](./API.md) §2）；模板见 `services/plans.py`。

---

## 4. 邮件链路怎么排障

| 现象 | 先查 |
|------|------|
| `/v0` 502 / 无响应 | NAS `mail-api` · 隧道 `:18091` · 华为 Nginx 是否指到 `:18091` |
| 建箱失败 `mailu_error` | NAS Mailu admin · `MAILU_API_*` · API 限流 |
| API 发信成功但对方收不到 | Mailu 队列 · 华为 Postfix 中继 · DNS/DKIM · 对方拒信 |
| 对方已寄出但 API `GET messages` 没有 | 该 inbox 是否有 `password`（原 inbox_secrets）；`INBOUND_SYNC`；本机 IMAP |
| IMAP 登录失败 | Key 是否对应该邮箱；admin `nginx.py` 回调；993 转发 |
| 运营台空白 / 接口 404 | 前端是否打 `/v0/extensions/llmworld/ops`；`ops/health` 是否 `mode=v0-store`；Key 是否无限制且在 `OPS_ORG_IDS` |
| 华为磁盘又出现 `mail_api.db` | 单元是否被误 unmask；立即停写并迁回 NAS |

### AgentPost 契约完备扫描（191 op，不含扩展）

对照上游 `specs/agentmail.openapi.json`，经**公网**逐条调用：鉴权可调、`2xx`、响应形状对齐 OpenAPI（允许空列表；缺 required 字段记 FAIL）。

```bash
cd AgentPost
HUMAN_EMAIL=you@example.com \
MAIL_API_BASE=https://agentmail.llmworld.net \
python3 compat/contract_scan.py
# 报告：/tmp/agentmail_contract_report_<tag>.json
# 退出码非 0 = 存在 FAIL（含 schema_shape 与 http）
```

范围：**仅 AgentPost `/v0`**；不含 `/v0/extensions/llmworld`、`/ops`、`/internal`。  
协议面回归：`HUMAN_EMAIL=... python3 compat/test_imap_smtp.py`。  
冒烟：`MAIL_API_BASE=https://agentmail.llmworld.net python3 compat/harness.py`。

验收入站全链路：

```bash
MAIL_API_BASE=https://agentmail.llmworld.net \
E2E_SMTP_HOST=agentmail.llmworld.net \
python3 compat/e2e_inbound.py
```

退信上报：

```bash
INTERNAL_AUTH_SECRET=... MESSAGE_ID='...' /opt/llmworld-ops/report-bounce.sh
```

---

## 5. 脚本清单（`ops/`）

| 脚本 | 跑在哪 | 做什么 |
|------|--------|--------|
| `deploy-mail-api-nas.sh` | 开发机 → NAS | **生产**发布控制面（uv + CPython 3.12） |
| `cutover-mail-api-to-nas.sh` | 开发机 | 迁库 + 隧道 `:18091` + Nginx 切流 + mask 华为单元 |
| `deploy-mail-api.sh` | 开发机 → 华为 | **遗留**；华为单元已 mask，勿用于生产 |
| `deploy-ops-console.sh` | 开发机 → 华为 | 发布运营台（需能 build 镜像） |
| `check-health.sh` | 华为 cron | 服务 / 磁盘 / 证书 / API / 隧道 |
| `check-tunnel.sh` | NAS | 隧道与 Mailu 容器 |
| `check-dkim.sh` | 任意 | DKIM DNS |
| `backup-admin-db.sh` | **NAS**（迁库后） | 备份运营/配额相关库 |
| `backup-mailu.sh` | NAS | 打包 `/mailu` 关键数据 |
| `report-bounce.sh` | 华为（经隧道打 NAS API） | 退信事件写入 API |
| `install-cron.sh` | 对应机 | 安装定时任务 |
| `cleanup-retention.sh` | **NAS** cron | 日清：超 7 天硬删 + 超配额兜底腾位 |

告警默认发到 `ALERT_TO=admin@llmworld.net`。

保留 / 加密细节见上文 §3「保留清理与落盘加密」。

---

## 6. IMAP/SMTP 鉴权（AgentPost API Key）

Mailu 真正验密在 **front → admin**（`/app/mailu/internal/nginx.py`），不是 Dovecot checkpassword。

NAS 覆盖：

| 路径 | 作用 |
|------|------|
| `/mailu/overrides/admin/nginx.py` | 密码失败后回调 `mail-api /internal/auth/imap`（支持受限 API Key）；SMTP/submission 另查 `/internal/smtp/check` 配额（`admin@` 等系统账号跳过，避免 OTP 发信死锁） |
| `/mailu/overrides/admin/default.sieve` | SMTP 发信自动进 `Sent`（配合 postfix `sender_bcc` → `localpart+sent@`） |
| `/mailu/overrides/postfix/postfix.cf` + `sender_bcc.pcre` | 出站盲抄到 `+sent`；`check_policy_service inet:192.168.3.22:10031` 日配额硬拦截 |
| `/mailu/overrides/dovecot/llmworld-auth.secret` | 与 NAS `INTERNAL_AUTH_SECRET` 一致；需 `chmod 644` 以便容器内 `mailu` 用户可读 |
| `mailu.env`：`LLMWORLD_AUTH_SECRET` / `LLMWORLD_AUTH_URL` | 密钥 + 回调（生产：`http://192.168.3.22:8091/internal/auth/imap`）；可选 `LLMWORLD_SMTP_CHECK_URL` |
| `/mailu/overrides/dovecot/dovecot.conf` | 文件夹名 `Spam`（替代 Mailu 默认 `Junk`） |
| `mailu.env`：`RELAYNETS=192.168.3.0/24` | 把 NAS LAN / edge relay 纳入 rspamd `local_networks`，避免外部入站被当成直连 SPF 失败而 `554` / `security_review` |
| `/mailu/overrides/rspamd/local_subnet.map`（挂到 antispam `/conf/local_subnet.map`） | Jinja 模板让 `RELAYNETS` 也写入 `local_subnet.map`（Mailu 默认 map 不含该项） |

改 admin 覆盖后：`docker compose --env-file mailu.env up -d --force-recreate admin`。  
改 postfix 覆盖后：`docker compose --env-file mailu.env up -d --force-recreate smtp`（或 Mailu 文档中的 postfix 服务名）。  
改 rspamd `RELAYNETS` / map 后：`docker compose --env-file mailu.env up -d antispam`，确认 `options.inc` 含 `192.168.3.0/24`。详见 `overrides/rspamd/README.md`。  
建箱时写入的 unrestricted API Key 仍可作为 Mailu 本地密码；其它 Key 走 llmworld 回调。

`IMAP_REQUIRE_UNRESTRICTED_KEY=0`（mail-api `.env`）时：受限 Key 凑齐 8 个 IMAP 权限即可登录。

### SMTP 纳入配额 / 发信记录

| 组件 | 作用 |
|------|------|
| `mail-api` `inbound_sync` | 同步 IMAP `Sent` → 出站投影（`labels=sent`）；按 `external_message_id` 与 API 去重；非 backfill 计配额 + 积分 + `message.sent` |
| `mail-api` `SMTP_POLICY_*` | 默认监听 `0.0.0.0:10031`，Postfix policy → `POST /internal/smtp/check` |
| `inboxes.sent_uidvalidity` / `sent_last_uid` | Sent 文件夹同步游标（与 INBOX 的 `uidvalidity`/`last_uid` 分立） |

防火墙需允许 Mailu smtp 容器访问 NAS `192.168.3.22:10031`。`SMTP_POLICY_ENABLED=0` 可关 policy 监听（AUTH 门禁仍可用）。

注意：mail-api 自己走 SMTP（API 发信 / OTP）时，AUTH 会回调本进程 `/internal/smtp/check`。发信必须 `asyncio.to_thread`（或等价），否则单 worker 会死锁成 `454`。专项冒烟：`ops/check-smtp-mgmt.py`（在 NAS 上跑）。
