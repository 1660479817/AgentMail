# llmworld 邮件 · 数据库说明

> **权威源码：** `mail-api/db.py`（`Store._init`）  
> **库文件：** NAS `/opt/mail-api/mail_api.db`（环境变量 `MAIL_API_DB`）  
> **维护约定：** 凡增删表、改字段、改含义，**必须同步更新本文**，并在 [CHANGELOG.md](./CHANGELOG.md) 记一笔。

本库是控制面元数据（用户、工作区、邮箱、鉴权、配额、API 投影等）。**邮件实体不在本库**，真相在 Mailu。运营台只读本库（`/v0/extensions/llmworld/ops`）。

### 产品模型 vs AgentPost 线名

| DB | AgentPost API 线名 |
|----|-------------------|
| `users.user_id` | `organization_id` |
| `workspaces.workspace_id` | `pod_id` |
| `users.email` | human / 绑定邮箱（`/v0/agent/human`） |

路径仍用 `/v0/organizations`、`/v0/pods` 等 AgentPost 路径；库内表名为 `users` / `workspaces`。

### Agent 开户（标准 AgentPost）

```
POST /v0/agent/sign-up   → 新建 users + user_settings + workspaces(default) + api_keys
POST /v0/agent/human     → 写入 users.email + 发 6 位 OTP 到该邮箱
POST /v0/agent/verify    → body `{otp_code}` 校验通过后 users.verified=1
POST /v0/inboxes         → 新建 inboxes（+ Mailu 开箱）+ user_links
```

**未 verify 不可用业务 API**（`require_auth` 拦截；仅允许 `human` / `verify` / `auth/me` / `organizations` 只读）。  
`POST /v0/inboxes` 另校验 `user_settings.max_inboxes`。bootstrap `DEFAULT_ORG_ID` 豁免验证门槛。  
OTP：24h 有效、最多 10 次错误尝试；同邮箱未过期则重发同一码。

**邮件策略**（`services/mail_policy.py`）：local-part 规则与保留字；删箱退役；发信 50 收件人 / 附件 10×10MB≤25MB / 禁可执行；冷启动须 unsubscribe；日新收件人配额；入站 SPF/DKIM/DMARC fail 剥壳且不触发 `message.received`；bounce/complaint 自动 outbound block。

**档位模板**（`services/plans.py` → `PLAN_LIMITS` → 写入 `user_settings` 主账号总额）：

| plan | max_inboxes | daily_send | daily_new_recipients | storage | retention | 单邮箱日发硬顶 |
|------|------------:|-----------:|---------------------:|--------:|----------:|---------------:|
| default | 2 | 300 | 0（关闭） | 1 GiB | 7d | 500 |
| pro | 5 | 1500 | 0（关闭） | 10 GiB | 7d | 500 |
| vip | -1（无限） | 0（无限） | 0（关闭） | 0（无限） | 7d | 0=绕过硬顶 |

`users.plan`：`default` / `pro` / `vip` / `custom`（`free`→default，`business`→pro；custom 不随模板覆盖）。  
日发送 / 存储再分配到各 `inboxes`（总和 ≤ 总额；新建默认 50/天，存储按剩余槽位均分；vip 新建为 0/0 无限）。日新收件人限制关闭时不执法。

---

## 1. 总览

| 项 | 说明 |
|----|------|
| 引擎 | SQLite |
| 现行表数 | **22**（users, user_settings, workspaces, user_links, inboxes, api_keys, threads, messages, drafts, webhooks, webhook_events, list_entries, quota_state, retired_addresses, pending_deletes, credential_claims, provision_rate, owner_otp, owner_otp_rate, owner_sessions, owner_devices, crypto_keys） |
| 主表链 | `users` → `workspaces` → `inboxes` → `messages`（+ `threads`） |

```
users  ← Agent 主体 / 真人绑定（email）
  ├── user_settings     ← 全局限额与保留策略
  ├── user_links        ← 用户与 workspace/inbox/domain 关联
  ├── workspaces        ← 项目 / 工作区（API: pods）
  ├── api_keys
  ├── owner_sessions / owner_devices / owner_otp / owner_otp_rate  ← 主人控制台登录
  ├── retired_addresses（平台级）
  └── inboxes  ← 已注册的 AgentPost 邮箱（域 = 配置 MAIL_DOMAIN，如 llmworld.net）
        ├── crypto_keys      ← 端侧 e2e 公钥目录（私钥不上服务器）
        ├── threads / messages / drafts
        ├── quota_state
        ├── list_entries（出站 block 等）
        └── webhooks → webhook_events

未实现能力（自定义域名 / 日历 / 转发 / 大文件 files / apps）：对应 `/v0` 路径一律 **501 `not_implemented`**，不落库。
```

启动时若仍有旧表 `organizations` / `pods`，会一次性迁到 `users` / `workspaces` 并 `DROP`。

---

## 2. 表与字段

时间字段均为 UTC ISO 文本（如 `2026-11-25T02:00:00Z`）。`INTEGER` 布尔一般为 `0/1`。带 `_json` 后缀的存 JSON 文本。

### 2.1 users — 用户（Agent 主体）

| 字段 | 类型 | 说明 |
|------|------|------|
| user_id | TEXT PK | 用户 ID（API 线名 `organization_id`，前缀常为 `org_`） |
| email | TEXT UNIQUE NOCASE | 绑定的真人联系邮箱（`/v0/agent/human`） |
| display_name | TEXT | 显示名（与 nickname 同步） |
| nickname | TEXT | 昵称（默认 = email；空时回退 email） |
| phone | TEXT | 手机号 |
| address | TEXT | 地址 |
| company | TEXT | 公司 |
| avatar_path | TEXT | 头像本地路径（`attachments/avatars/{user_id}.*`） |
| verified | INTEGER | 是否已验证 |
| points | INTEGER | 用户积分（默认 0；日首封发信 +1；升 Pro=1 / Business=7） |
| plan | TEXT | 档位：`default` / `pro` / `custom`（`free`→default，`business`→pro） |
| status | TEXT | 默认 `active` |
| verify_otp | TEXT | 发给 human 邮箱的 6 位 OTP（验证成功后清空） |
| verify_otp_expires_at | TEXT | OTP 过期时间（UTC，默认签发后 24h） |
| verify_otp_attempts | INTEGER | 错误尝试次数（满 10 次须等过期后重发） |
| created_at / updated_at | TEXT | |

### 2.2 user_settings — 用户全局配置

| 字段 | 类型 | 说明 |
|------|------|------|
| user_id | TEXT PK | |
| message_retention_days | INTEGER | 消息保留天数（全档 **7**；读过滤 + 日清硬删） |
| storage_quota_bytes | INTEGER | 主账号存储总额（再分配到各 inbox） |
| attachment_max_bytes | INTEGER | 单附件上限 |
| daily_send_limit | INTEGER | 主账号日发送总额（再分配到各 inbox） |
| daily_new_recipients_limit | INTEGER | 主账号日新收件人上限（账号级统一计数） |
| max_inboxes | INTEGER | 可创建邮箱上限 |
| extra_json | TEXT | 扩展配置 |
| updated_at | TEXT | |

默认值 = **default** 模板（见 `services/plans.py`）。改档：ops `PATCH .../organizations/{id}/plan`（`default`/`pro` 覆盖数字；`custom` 只改标签）。  

**存储 / 保留：**
- 写入（发信/入站）超配额 → **删最旧、留最新** 再写入（`ensure_storage_room`）
- 读 API：超过 `message_retention_days`（7）的消息不可见
- 硬删：日清 cron `ops/cleanup-retention.sh` + 进程内每日兜底

**落盘加密（普通/云侧加密，非 E2E）— `enc:v1`：**
- `AT_REST_KEY`（AES-256-GCM）配置后自动开启；进程持钥，内存中明文便于投递/搜索
- 加密字段：`messages`/`drafts` 的 text/html/extracted_*；附件文件内容
- 不加密：主题、预览、地址等元数据（列表/路由需要）
- 旧明文行兼容可读；丢密钥则密文不可恢复

**端侧 e2e（Path B）— `enc:v2`：**
- 端侧 X25519 密钥对；**仅公钥**进 `crypto_keys`；正文形态 `enc:v2:x25519-seal:<kid>:<blob>`
- 服务端对 `enc:v2:` **透传**（不二次 `AT_REST` seal/unseal）
- 发信 `crypto_mode=e2e`：单收件人、本域、body 必须已是 `enc:v2`；预览固定 `[e2e encrypted]`
- 消息 API 返回 `body_crypto`: `e2e` | `server` | `none`

### 2.3 workspaces — 工作区（API: pods）

| 字段 | 类型 | 说明 |
|------|------|------|
| workspace_id | TEXT PK | API 线名 `pod_id` |
| user_id | TEXT | 所属用户 |
| name | TEXT | 名称（默认有 `default`） |
| client_id | TEXT | 客户端关联/幂等 |
| created_at / updated_at | TEXT | |

### 2.4 user_links — 用户关联表

| 字段 | 类型 | 说明 |
|------|------|------|
| link_id | TEXT PK | |
| user_id | TEXT | |
| link_type | TEXT | `workspace` / `inbox` |
| target_id | TEXT | 目标 ID（workspace_id / inbox_id） |
| status | TEXT | 默认 `active` |
| created_at / updated_at | TEXT | |
| UNIQUE(user_id, link_type, target_id) | | |

启动时由 workspaces / inboxes 回填；创建 inbox / pod 时也会写入。工作区归属以业务表（`inboxes.workspace_id` 等）为准，本表不冗余。

### 2.5 domains — 已移除（API stub）

自定义域名不落库。平台发信域由环境变量 `MAIL_DOMAIN`（如 `llmworld.net`）决定；`/v0/domains*` 一律 501。

### 2.6 inboxes — 邮箱（业务枢纽）

| 字段 | 类型 | 说明 |
|------|------|------|
| inbox_id | TEXT PK NOCASE | 常与 email 同值 |
| user_id / workspace_id | TEXT | 归属 |
| email | TEXT UNIQUE NOCASE | 邮箱地址 |
| display_name | TEXT | 显示名 |
| client_id | TEXT | 创建幂等键 |
| status | TEXT | 如 `active` / `deactivated` |
| deactivate_at | TEXT | 计划停用时间 |
| signature_json | TEXT | 签名配置 |
| metadata_json | TEXT | 扩展元数据 |
| daily_send_limit | INTEGER | 本邮箱日发送分配（各邮箱之和 ≤ `user_settings.daily_send_limit`） |
| storage_quota_bytes | INTEGER | 本邮箱存储分配（各邮箱之和 ≤ `user_settings.storage_quota_bytes`） |
| password | TEXT | IMAP/SMTP 同步用密码 |
| uidvalidity | INTEGER | IMAP INBOX UIDVALIDITY |
| last_uid | INTEGER | INBOX 已同步最大 UID |
| sent_uidvalidity | INTEGER | IMAP Sent UIDVALIDITY |
| sent_last_uid | INTEGER | Sent 已同步最大 UID（SMTP 出站投影游标） |
| created_at / updated_at | TEXT | |

### 2.7 api_keys — API 密钥

| 字段 | 类型 | 说明 |
|------|------|------|
| api_key_id | TEXT PK | |
| user_id | TEXT | 作用域用户（API: organization） |
| workspace_id / inbox_id | TEXT | 可收窄到 workspace / 单邮箱；皆空且无 permissions ≈ 平台无限制 Key |
| name | TEXT | 名称 |
| prefix | TEXT | 展示用前缀 |
| token_hash | TEXT UNIQUE | 密钥哈希 |
| permissions_json | TEXT | 权限；`NULL` 表示 unrestricted |
| enabled | INTEGER | |
| expires_at / created_at | TEXT | |

### 2.8 threads — 会话

| 字段 | 类型 | 说明 |
|------|------|------|
| thread_id | TEXT PK | |
| inbox_id | TEXT | |
| labels_json | TEXT | 标签列表 |
| subject / preview | TEXT | |
| senders_json / recipients_json | TEXT | 参与人汇总 |
| last_message_id | TEXT | 最新消息 |
| message_count / size | INTEGER | |
| timestamp / received_timestamp / sent_timestamp | TEXT | |
| created_at / updated_at | TEXT | |

### 2.9 messages — 消息 API 投影（非 Mailu 真相库）

| 字段 | 类型 | 说明 |
|------|------|------|
| message_id | TEXT PK | |
| inbox_id / thread_id | TEXT | |
| labels_json | TEXT | 如 unread |
| timestamp | TEXT | 邮件时间 |
| from_addr | TEXT | 发件人 |
| reply_to_json / to_json / cc_json / bcc_json | TEXT | 地址列表 JSON |
| subject / preview | TEXT | 明文（列表/搜索元数据） |
| text / html | TEXT | 正文；`enc:v1:…` 服务端落盘密文，或 `enc:v2:…` 端侧 e2e 密文 |
| extracted_text / extracted_html | TEXT | 抽取正文；同上可加密（e2e 时通常为空） |
| attachments_json | TEXT | 附件元数据（文件本体在 `ATTACH_DIR`，可加密） |
| in_reply_to / references_json | TEXT | 回复链 |
| headers_json | TEXT | 原始头 |
| authentication_results_json | TEXT | SPF/DKIM 等 |
| agent_armor_json | TEXT | Agent 扩展 |
| track_opens / opened_at | INTEGER / TEXT | 打开追踪 |
| size | INTEGER | |
| raw_path | TEXT | 原始文件路径 |
| external_message_id | TEXT | 外部 Message-ID（IMAP / 本域投影去重） |
| imap_uid | INTEGER | IMAP UID |
| delivery_status | TEXT | 出站：`accepted` → `delivered`\|`bounced`\|`rejected`（DSN 更新） |
| created_at / updated_at | TEXT | |

### 2.10 drafts — 草稿

| 字段 | 类型 | 说明 |
|------|------|------|
| draft_id | TEXT PK | |
| inbox_id / client_id | TEXT | |
| labels_json | TEXT | |
| reply_to_json / to_json / cc_json / bcc_json | TEXT | |
| subject / preview | TEXT | preview 明文 |
| text / html | TEXT | 可落盘加密（`enc:v1:…`） |
| attachments_json | TEXT | |
| in_reply_to / forward_of / references_json | TEXT | |
| send_status / send_at | TEXT | 发送状态 / 定时 |
| created_at / updated_at | TEXT | |

### 2.11 webhooks — Webhook 订阅

| 字段 | 类型 | 说明 |
|------|------|------|
| webhook_id | TEXT PK | |
| user_id / workspace_id / inbox_id | TEXT | 作用域 |
| url / secret | TEXT | 回调 URL 与签名密钥 |
| event_types_json | TEXT | 订阅事件 |
| workspace_ids_json / inbox_ids_json | TEXT | 过滤（API 线名 `pod_ids`） |
| headers_json | TEXT | 自定义头 |
| enabled | INTEGER | |
| client_id | TEXT | |
| is_polling | INTEGER | 1=轮询取事件，不主动 POST |
| created_at / updated_at | TEXT | |

### 2.12 webhook_events — Webhook 事件队列

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK AUTOINCREMENT | |
| webhook_id | TEXT | |
| event_type | TEXT | |
| payload_json | TEXT | 事件体 |
| created_at | TEXT | |
| delivered | INTEGER | 是否已投递/已拉取 |

### 2.13 list_entries — 黑白名单

| 字段 | 类型 | 说明 |
|------|------|------|
| id | TEXT PK | |
| user_id / workspace_id / inbox_id | TEXT | |
| direction | TEXT | inbound / outbound |
| list_type | TEXT | block / allow 等 |
| entry | TEXT NOCASE | 地址或域名 |
| entry_type | TEXT | 默认 `address` |
| reason | TEXT | |
| read_only | INTEGER | |
| created_at | TEXT | |

### 2.14 forwarding / files — 已移除（API stub）

- **forwarding / files / calendar / apps**：对应路径一律 501（发信附件仍走消息 `attachments`）

### 2.15 quota_state — 发送配额

合并原 `send_counters` + `known_recipients`。主键 `(inbox_id, kind, key)`。

| kind | key | 字段用法 |
|------|-----|----------|
| `day` | 日期 `YYYY-MM-DD`（**Asia/Shanghai**，北京 0 点换日） | `sent` = 当日发送次数；`new_recipients` = 当日新收件人数 |
| `recipient` | 收件人邮箱 | `first_seen_day` = 首次出现日；sent/new_recipients 一般为 0 |

### 2.15b contacts / contact_groups / contact_group_members — 账号级通讯录

组织（`user_id`）共用一本通讯录；收发信自动 upsert，主人可手动维护与分组。

**contacts**

| 字段 | 类型 | 说明 |
|------|------|------|
| contact_id | TEXT PK | |
| user_id | TEXT | 组织 |
| email | TEXT NOCASE | 与 `user_id` 唯一 |
| display_name / note | TEXT | 名称 / 备注 |
| source | TEXT | `auto` \| `manual` |
| first_seen_at / last_seen_at | TEXT | |
| hidden | INTEGER | 删除后置 1，自动 sync 不复活 |
| edited_at / created_at / updated_at | TEXT | |

**contact_groups**：`group_id, user_id, name, sort_order, created_at, updated_at`  
**contact_group_members**：`(group_id, contact_id)` PK，多对多。

主人 API：`/v0/extensions/llmworld/owner/contacts`、`/contact-groups`。

### 2.15c crypto_keys — 端侧 e2e 公钥目录

挂在 inbox 上；私钥永不入库。

| 字段 | 类型 | 说明 |
|------|------|------|
| kid | TEXT PK | 公钥指纹（SHA-256 前 16 hex） |
| inbox_id | TEXT NOCASE | 归属邮箱 |
| user_id | TEXT | 组织 |
| alg | TEXT | 目前仅 `x25519-seal` |
| public_key | TEXT | base64 原始 32 字节 X25519 公钥 |
| revoked | INTEGER | 1=已吊销；PUT 新钥时旧钥自动吊销 |
| created_at / rotated_at | TEXT | |

API：`PUT/GET/DELETE .../inboxes/{id}/crypto/keys`；发信前 `GET .../crypto/keys?email=`。

### 2.16 retired_addresses — 已注销地址

| 字段 | 类型 | 说明 |
|------|------|------|
| address | TEXT PK NOCASE | 禁止再开同名 |
| retired_at | TEXT | |
| reason | TEXT | |

### 2.17 pending_deletes — 删箱二次确认令牌

| 字段 | 类型 | 说明 |
|------|------|------|
| token | TEXT PK | 确认令牌 |
| inbox_id / user_id | TEXT | |
| expires_at / created_at | TEXT | 默认约 10 分钟 |

确认后删除 inbox、写 `retired_addresses`、清本表；ops `POST .../retired-addresses/{addr}/unretire` 仅清退役记录。

### 2.18 credential_claims — 主人领取 API Key

| 字段 | 类型 | 说明 |
|------|------|------|
| token | TEXT PK | 一次性领取令牌 |
| user_id / inbox_id / api_key_id | TEXT | |
| api_key_sealed | TEXT | 领取前密封存放；领取后清空 |
| expires_at / created_at / claimed_at | TEXT | 默认约 24h |

### 2.19 provision_rate — 按主人邮箱开通频控

| 字段 | 类型 | 说明 |
|------|------|------|
| human_email | TEXT PK NOCASE | |
| last_at / day / day_count | TEXT / TEXT / INT | 间隔与日上限 |

### 2.20 owner_otp — 主人控制台登录 OTP

| 字段 | 类型 | 说明 |
|------|------|------|
| human_email | TEXT PK NOCASE | 外部邮箱 |
| user_id | TEXT | 对应 org |
| otp | TEXT | 6 位码 |
| expires_at | TEXT | 默认签发后 **10 分钟** |
| attempts | INTEGER | 错误尝试；满 **5** 次须等过期后重发 |
| last_sent_at / created_at | TEXT | |

与 Agent 验人 OTP（`users.verify_otp`）独立。

### 2.21 owner_otp_rate — 主人控制台邮件频控

| 字段 | 类型 | 说明 |
|------|------|------|
| human_email | TEXT PK NOCASE | |
| last_at / day / day_count | TEXT / TEXT / INT | 最小间隔 **60s**、每日上限 **10**（登录 OTP + reclaim 邮件共用，避免邮箱轰炸） |

勿与 `provision_rate` 混用。

### 2.22 owner_sessions — 主人控制台会话

| 字段 | 类型 | 说明 |
|------|------|------|
| session_id | TEXT PK | |
| token_hash | TEXT UNIQUE | Bearer `ow_…` 的 SHA-256 |
| user_id | TEXT | |
| expires_at / created_at | TEXT | 默认会话 **7 天** |

### 2.23 owner_devices — 主人控制台信任设备

| 字段 | 类型 | 说明 |
|------|------|------|
| device_id | TEXT PK | |
| token_hash | TEXT UNIQUE | 设备凭证 `od_…` 的 SHA-256 |
| user_id | TEXT | |
| human_email | TEXT NOCASE | 展示/回填邮箱 |
| expires_at | TEXT | 默认 **90 天**；每次成功一键登录会滑动续期 |
| last_used_at / created_at | TEXT | |

退出登录只删 `owner_sessions`，不删本表。前端把 `device_token` 存在本机；「忘记此设备」调 revoke。

## 3. 索引

| 名称 | 定义 |
|------|------|
| idx_messages_inbox | `messages(inbox_id, timestamp)` |
| idx_messages_external | `messages(inbox_id, external_message_id)` |
| idx_threads_inbox | `threads(inbox_id, updated_at)` |
| idx_webhooks_user | `webhooks(user_id)` |
| idx_user_links_user | `user_links(user_id, link_type)` |
| idx_workspaces_user | `workspaces(user_id)` |
| idx_owner_devices_user | `owner_devices(user_id)` |
| idx_owner_devices_hash | `owner_devices(token_hash)` |

---

## 4. 变更清单（维护用）

改库时按行追加；并更新上文对应章节。

| 日期 | 变更 | 作者/备注 |
|------|------|-----------|
| 2026-11-27 | `crypto_keys` + `enc:v2` 端侧 e2e 公钥目录 / 透传 | 见 CHANGELOG |
| 2026-11-27 | `owner_devices`（信任设备 / 一键登录，默认 90 天滑动） | 见 CHANGELOG |
| 2026-11-25 | 落盘加密：messages/drafts 正文 + 附件文件（`AT_REST_KEY`） | 见 CHANGELOG |
| 2026-11-25 | 保留：写时腾位保最新；读过滤 7 天；日清硬删 | 见 CHANGELOG |
| 2026-11-25 | `users.plan` + 三档模板；保留 7 天 / 超配额删最旧 | 见 CHANGELOG |
| 2026-11-25 | 邮件策略 1～8（mail_policy / 入站降级 / bounce block） | 见 CHANGELOG |
| 2026-11-25 | `users` 增加 verify_otp / expires / attempts；human 发信 verify 验码 | 见 CHANGELOG |
| 2026-11-26 | `credential_claims` + `provision_rate`（主人协助开通） | 见 CHANGELOG |
| 2026-11-26 | `owner_otp` + `owner_otp_rate` + `owner_sessions`（主人控制台） | 见 CHANGELOG |
| 2026-11-26 | `inboxes.sent_uidvalidity` / `sent_last_uid`（SMTP Sent 同步） | 见 CHANGELOG |
| 2026-11-26 | `inbox_limit`→`max_inboxes`；`pending_deletes`；`messages.delivery_status` | 见 CHANGELOG |
| 2026-11-25 | 未 verify 不可用业务 API；`max_inboxes` 创建时执法 | 见 CHANGELOG |
| 2026-11-25 | 删除 `user_settings.domain_limit`（自定义域名已 stub） | 见 CHANGELOG |
| 2026-11-25 | `users.points` 用户积分占位（默认 0） | 见 CHANGELOG |
| 2026-11-25 | 删除 `forwarding`/`files` 表；API stub（保留 webhooks、list_entries） | 见 CHANGELOG |
| 2026-11-25 | 删除 `domains` 表；自定义域名 API stub（同日历）；邮箱只用 `MAIL_DOMAIN` | 见 CHANGELOG |
| 2026-11-25 | 去掉 `users.tier`（配额只看 `user_settings`）；`user_links` 去掉 `role`/`workspace_id` | 见 CHANGELOG |
| 2026-11-25 | `organizations`/`pods` → `users`/`workspaces`；新增 `user_settings`/`user_links`；子表列 `organization_id`→`user_id`、`pod_id`→`workspace_id` | 见 CHANGELOG |
| 2026-11-25 | 删除 `invites`；开户仅 AgentPost `/v0/agent/*` | 见 CHANGELOG |
| 2026-11-25 | 精简卫星表（字段并入 users/inboxes、quota_state） | 见 CHANGELOG |

---

## 5. 相关代码

| 路径 | 作用 |
|------|------|
| `mail-api/db.py` | Schema + Store API |
| `mail-api/services/plans.py` | 档位 → `user_settings` 模板 |
| `mail-api/services/retention.py` | 写时腾位 / 读 cutoff / 日清 |
| `mail-api/services/at_rest.py` | 落盘 AES-GCM（`enc:v1`；`enc:v2` 透传） |
| `mail-api/services/crypto_keys.py` | 端侧 e2e 公钥目录 |
| `agent-pack/llmworld-mail/crypto_e2e.py` | Agent 端 seal/open 示例 |
| `mail-api/services/mail_policy.py` | local-part / 附件 / 入站认证策略 |
| `mail-api/services/inbound_sync.py` | IMAP INBOX + Sent → 投影库 |
| `mail-api/services/smtp_policy.py` | Postfix policy → `/internal/smtp/check` |
| `ops/cleanup-retention.sh` | NAS 日清入口 |
| `ops/cleanup_test_data.py` | 清测试数据（表名需与本文一致） |
