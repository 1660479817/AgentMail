# Changelog

## 2026-11-27 — 日配额按北京时间 0 点重置

- `quota_day()` = `Asia/Shanghai` 日历日；日发信 / 日新收件人 / 日积分桶改用此日键（不再用 UTC 0 点）
- `GET .../send-quota` 增加 `timezone: Asia/Shanghai`

## 2026-11-27 — 站内端侧 e2e（公钥目录 / enc:v2）

- 新表 `crypto_keys`；`PUT/GET/DELETE .../crypto/keys` + `GET .../crypto/keys?email=`
- 发信支持 `crypto_mode=plain|e2e`；e2e 要求单本域收件人且 body 已是 `enc:v2:x25519-seal:…`
- `at_rest` 对 `enc:v2` 透传；消息返回 `body_crypto`；预览 `[e2e encrypted]`
- Agent 示例：`agent-pack/llmworld-mail/crypto_e2e.py`、`e2e_example.py`

## 2026-11-27 — 修复系统 OTP 发信被 SMTP 配额门禁卡死

- 根因：mail-api 用 `admin@` 发 OTP 时 SMTP AUTH 回调 `/internal/smtp/check`，同进程死锁 → `454 Temporary authentication failure`
- `/internal/smtp/check`：非 AgentMail 邮箱直接放行；Mailu `nginx.py` 对 `admin/noreply/...` 跳过配额 HTTP
- API `messages/send` / reply / forward 与 owner OTP：`asyncio.to_thread` 发 SMTP，避免堵死事件循环（业务邮箱 AUTH 仍要查配额）

## 2026-11-27 — 主人控制台信任设备 / 一键登录

- 新表 `owner_devices`；OTP 登录额外签发 `device_token`（`od_…`，默认 90 天，使用时滑动续期）
- `POST /login/device` 用设备凭证换新 `owner_session`；`POST /login/device/revoke` 解除绑定
- `logout` 仍只删会话；控制台退出后登录页可一键回到已绑定账号

## 2026-11-26 — SMTP 发信纳入配额 / 发信记录

- IMAP sync 增加 `Sent` 文件夹投影为出站（`labels=sent`）；与 API 行按 `external_message_id` 去重
- `inboxes.sent_uidvalidity` / `sent_last_uid`；非 backfill 计日配额 + 积分 + `message.sent`
- 新增 `POST /internal/smtp/check`；mail-api 监听 Postfix policy（默认 `:10031`）
- Mailu：`postfix.cf` `check_policy_service`；`admin/nginx.py` 在 SMTP AUTH 时查配额
- API 发信改为先 `check`、SMTP 成功后再 `consume`（与 SMTP 门禁共用同一计数视角）

## 2026-11-26 — 用户资料：昵称/手机/地址/公司/头像

- `users` 新增 `nickname`（默认=邮箱）、`phone`、`address`、`company`、`avatar_path`
- Owner：`PATCH /me` 改资料；`POST/GET/DELETE /me/avatar` 上传/读取/删除头像（≤2MiB，jpeg/png/webp/gif）
- 账号页可编辑资料并更换头像

## 2026-11-26 — 积分上线（日发信 + 升档兑换）

- 初始 0 分；账号每天首次成功发信 +1（UTC 日，`quota_state.kind=points_day`）
- 自助升档：Free→Pro 扣 1 分；Pro→Business 扣 7 分（`POST /v0/extensions/llmworld/owner/upgrade`）
- Owner `/me` 返回 `points` / `points_meta`；账号页可查看积分并兑换升档

## 2026-11-26 — 主账号配额 + 邮箱可分配日发/存储

- 档位日发送 / 存储为**主账号总额**；`inboxes.daily_send_limit` / `storage_quota_bytes` 为各邮箱分配，总和不得超过总额
- 新建 / 开通默认分配 **50 封/天 + 1 GiB**（不超过剩余额度）
- **每日新收件人**改为账号级计数（`quota_state` 桶 `__user__:{user_id}`）；联系人本身即账号级
- Owner 控制台侧栏与页面改为「邮箱管理」；可在界面调整单邮箱日发/存储
- 文档：`zh|en/AgentMail.md`、`API.md`、`README.md` 同步说明

## 2026-11-26 — 对接文档统一为 AgentMail.md

- 中文 / 英文均命名 `AgentMail.md`，分目录：`zh/AgentMail.md`、`en/AgentMail.md`
- 公网：`/app/zh/AgentMail.md`、`/app/en/AgentMail.md`（`charset=utf-8`）；旧 `/app/AgentMail.md`、`/app/AGENT.md` 301 到中文
- 根目录原 `AGENT.md` / `AgentMail.md` 改为迁移说明；一键接入提示词默认指向中文文档

## 2026-11-26 — 账号级联系人（混合 + 分组）

- 新表：`contacts` / `contact_groups` / `contact_group_members`（组织共用；删除 = `hidden`）
- 发信配额记账与入站 `ingest_inbound` 自动 upsert；列表 GET 时轻量 reconcile
- Owner API：`/v0/extensions/llmworld/owner/contacts`、`/contact-groups`
- 控制台侧栏「联系人」页：分组筛选、搜索、增删改、多选分组

## 2026-11-26 — 主人控制台（Owner Console）

- 新前端 `owner-console/` → 公网 `/app/`：OTP 登录、Claim 人话页、总览 / 邮箱详情 / API Key / Webhook / 账号
- 新 API：`/v0/extensions/llmworld/owner/*`（session `ow_…`；与 Agent OTP / provision_rate 独立）
- 新表：`owner_otp`、`owner_otp_rate`、`owner_sessions`；登录 OTP 10 分钟 / 60s·日 10 封频控
- provision 领取邮件链接改为 `/app/claim/{token}`；JSON Claim 仍保留在 `/v0/agent/claim/{token}`
- 部署：`ops/deploy-owner-console.sh`、`ops/nginx-app.conf`（华为 :8092）

## 2026-11-26 — 主人协助开通（provision / claim）

- 推荐路径：`POST /v0/agent/provision` → 向 `human_email` 发一次性领取链接 → `GET /v0/agent/claim/{token}` 取 `api_key`
- 新表：`credential_claims`、`provision_rate`；按主人邮箱复用已验证 org + free 配额
- 旧 OTP（`sign-up` / `human` / `verify`）接口保留，暂不作为推荐流程
- 文档：AGENT.md / AgentMail.md / API.md 主闭环改为 provision

## 2026-11-26 — 禁止用平台域做验人邮箱

- `POST /v0/agent/human`：拒绝 `@llmworld.net`（及当前 `MAIL_DOMAIN`），错误码 `human_email_platform_domain`
- 验人邮箱须为外部身份；平台域只用于 Agent 业务邮箱

## 2026-11-26 — 未实现能力一律 501

- domains / forwarding / calendar / files / apps / accounts / labs：不再返回空 200；统一 `501 not_implemented`
- AGENT.md / Skill 去掉「列举未实现功能」的说明

## 2026-11-26 — 实测纠偏（自发投影 / 配额可见 / 投递承诺）

- 修复 API 自发/本域：不再跳过同箱；入站去重忽略纯 `sent` 行，保证 `unread` + `message.received`
- `GET /v0/auth/me` 带出 `max_inboxes` / `settings`（与 `GET /v0/organizations` 一致）
- 文档收回「delivered/bounced 可用」承诺：DSN 未接线前只保证 `message.sent` + `accepted`
- 标明 `specs/openapi.json` = 上游快照；llmworld 增量以 AGENT/API/CHANGELOG 为准

## 2026-11-26 — P2 稳定协议（配额/删箱/分页/幂等/本域/投递）

- 配额字段一次对齐：`inbox_limit` → **`max_inboxes`**（DB 列 + API JSON + 错误码 `max_inboxes_exceeded`，不双写）
- 删箱二次确认：`DELETE` 无 token → 返回 `confirm_token`；带 token → 204 + `retired_addresses` + Mailu 删箱；ops `POST .../retired-addresses/{addr}/unretire` 可清退役（不对公网 Agent）
- 消息/会话列表 `page_token` 改为游标（timestamp+id）；旧纯数字 offset 仍兼容读
- Idempotency：同 key 同 body 回缓存；同 key 不同 body → **409 `idempotency_conflict`**
- 本域收件人发信后即时 inbound 投影；IMAP 按 `external_message_id` 去重（忽略纯 sent）
- 首次 IMAP sync / UIDVALIDITY 重置视为 **backfill**，默认不发 `message.received`
- 出站落库 `delivery_status=accepted`；DSN→delivered/bounced **接口已预留，生产未接线**

## 2026-11-26 — 真机反馈 P0/P1 修复

- 发信不再立即发 `message.delivered`（仅 `message.sent`=MTA 已接受；送达/退信靠 `/internal/delivery`）
- 出站收件人校验 → `422` + `errors[].path`；避免把输入错误打成 `502`
- Webhook：强制 `https://`；拒绝空 `event_types`；`[]` 不再等价于全订阅
- 未验证组织：`name`/`code` 均为 `org_unverified`
- 统一 RequestValidationError / Starlette 404 错误 envelope

## 2026-11-26 — 发信按 inbox 认证 SMTP

- 出站用该邮箱自身凭据提交（不再用固定 `SMTP_USER=admin` 代发任意 From）
- SMTP 失败改为 API `502 smtp_error`（不再吞异常仍 201）
- 平台 OTP 等系统信仍走 `.env` 的 `SMTP_USER` / `MAIL_FROM`

## 2026-11-26 — Agent 最小子集文档

- 新增 [AGENT.md](./AGENT.md)：开户 OTP → 建箱 → 收发 → Webhook 闭环 + 限额/错误/curl
- 刷新 `agent-pack/llmworld-mail/SKILL.md`；README 入口链到 AGENT.md

## 2026-11-25 — 文档同步（README / API / DATABASE / OPS）

- 汇总已落地：三档 plan、OTP verify、邮件策略、写时腾位 + 7 天读过滤/日清、落盘加密
- API：补 ops `GET/PATCH .../plans`、`/plan`；修正 internal 路径为 `/internal/auth/imap`
- OPS：`.env` 增加 `AT_REST_*` / `RETENTION_*`；密钥备份路径说明

## 2026-11-25 — 普通落盘加密（服务端托管）

- `services/at_rest.py`：AES-GCM；`AT_REST_KEY` 存在即启用（可 `AT_REST_ENCRYPTION=0` 关闭）
- 正文 + 附件落盘密文；API 读出解密；主题/预览/地址仍明文
- 依赖：`cryptography`

## 2026-11-25 — 存储写时腾位 + 保留读过滤 / 日清

- 超配额：发信/入站写入前 `ensure_storage_room`（删最旧、保最新）
- 超 7 天：列表/详情读路径直接过滤；硬删改日清（cron + 进程内 86400s 兜底）
- `ops/cleanup-retention.sh`；NAS cron `20 4 * * *`

## 2026-11-25 — 三档 plan + 7 天保留 / 超配额清理

- `users.plan`：`free` / `pro` / `business` / `custom`；模板在 `services/plans.py`
- Free：inbox 1、日发 50、日新收件人 50、存储 1GB；Pro：3 / 100 / 100 / 5GB；Business：10 / 500 / 200 / 20GB
- 全档 `message_retention_days=7`
- verify 成功套用 free；ops：`GET .../plans`、`PATCH .../organizations/{id}/plan`

## 2026-11-25 — 邮件策略 1～8（对齐 Grok Bot 可搬运项）

- 命名：`services/mail_policy.py` 统一 local-part 规则与保留字（含 billing/help/info/team/cursor/grok/xai…）
- 删箱：写入 `retired_addresses` + 清 `user_links`（地址永不重开）
- 发信：≤50 收件人；附件 ≤10 个 / 单文件 ≤10MB / 合计 ≤25MB；禁可执行后缀
- 冷启动：`cold_outreach` 必须单收件人 + `List-Unsubscribe` 头
- 日新收件人：继续执法 `user_settings.daily_new_recipients_limit`（`quota_state`）
- 入站认证失败：剥正文/附件，标 `unauthenticated`，只发 `message.security.review`（不发 `message.received`）
- 退信/投诉：自动写入 outbound `list_entries` block
- 未做：plus 别名文档、Skill「指令≠授权」（按产品暂缓）

## 2026-11-25 — human 邮箱 OTP 验证

- `POST /v0/agent/human`：写入 email 并向该地址发送 6 位 OTP（SMTP / `MAIL_FROM`）
- `POST /v0/agent/verify`：必须提交 `otp_code`；校验过期（24h）与尝试次数（≤10）
- `users` 增加 `verify_otp` / `verify_otp_expires_at` / `verify_otp_attempts`
- harness：错误码拒绝 + 从 NAS sqlite 读取 OTP 完成 verify

## 2026-11-25 — 验证门槛 + max_inboxes 执法

- 未 `verified` 的组织除 human/verify/me/organizations 外，鉴权即 403（`org_unverified`）
- `POST /v0/inboxes` 按 `user_settings.max_inboxes` 拦截超额创建
- `compat/harness.py`：先 human+verify；覆盖未验证拦截与 inbox 限额；日历期望 501 stub

## 2026-11-25 — 删除 user_settings.domain_limit

- 自定义域名已 stub，去掉 `user_settings.domain_limit`（启动迁移 DROP COLUMN）
- `/v0/organizations` 仍返回 `domain_limit: 0`（与 `domain_count` 一致）
- ops / 运营台不再展示域名限额

## 2026-11-25 — users.points 积分占位

- `users` 增加 `points INTEGER NOT NULL DEFAULT 0`（规则待定，仅字段）
- `/v0/organizations` 与 ops 组织详情带出 `points`

## 2026-11-25 — forwarding / files stub

- 删除 `forwarding`、`files` 表；对应 API 假实现（501 / 空列表）
- 保留 `webhooks`（推 Agent）与 `list_entries`（出站 block）

## 2026-11-25 — 自定义域名 stub（同日历）

- 删除 `domains` 表；`/v0/domains*` 假实现（列表空 / 写操作 501）
- 创建 inbox 仅允许平台域 `MAIL_DOMAIN`

## 2026-11-25 — 去掉 tier；精简 user_links

- 删除 `users.tier` 与 `TIER_LIMITS`；发送配额只读 `user_settings`
- `user_links` 去掉 `role`、`workspace_id`（归属以业务表为准）

## 2026-11-25 — User 模型：organizations → users

- DB：`organizations`/`pods` 迁数据后删除，改为 `users` / `workspaces`；新增 `user_settings`、`user_links`
- 子表列：`organization_id`→`user_id`，`pod_id`→`workspace_id`（API 线名仍为 organization_id / pod_id）
- Agent 开户写入 `users` + `user_settings`；限额从 `user_settings` 读取
- [DATABASE.md](./DATABASE.md) 同步为 17 表主链 `users → workspaces → inboxes`

## 2026-11-25 — 移除邀请开户，仅保留 Agent 注册

- 删除 `invites` 表与 `/v0/extensions/llmworld/invites/redeem`、`/v1/public/apply`（410）
- 清空 `admin-api/` 旧邀请/档位代码；文档与 Skill 改为 `/v0/agent/sign-up` 流程
- [DATABASE.md](./DATABASE.md)：开户模型 = users(email) + inboxes

## 2026-11-25 — 数据库精简 A+B+C + 下线 admin.db

- `mail_api.db`：`org_tiers` / `inbox_secrets` / `imap_sync_state` 并入 orgs/inboxes；`send_counters`+`known_recipients` → `quota_state`
- 去掉 `idempotency` / `metrics_events` 表（进程内缓存）；`calendar` / `apps` / `accounts` 假实现不落库
- 运营台只读 `mail_api.db`；移除 `legacy_admin` 挂载与 ops catch-all 代理
- 启动一次性迁移：`migrate_legacy_admin.py`（token/mailbox/quota/retired，不含 invites）
- 新增 [DATABASE.md](./DATABASE.md)；约定改 schema 必须同步更新该文档

## 2026-11-24 — 文档重定位：全量兼容优先

- README：阶段目标改为「邮局完善 → AgentMail 全量 `/v0` 兼容 → llmworld 扩展」；Agent 裁剪对接后置
- API：以 `specs/agentmail.openapi.json` 生成约 122 path / 191 operation 兼容清单；另列扩展与内部接口
- OPS：对齐上述阶段表述；**未改** `SKILL.md` / agent-pack

## 2026-11-24 — 六项收尾

- Mailu 开户接入 `/v0` 建箱；IMAP sync 入站进消息库/webhook
- 运营台改打 `/v0/extensions/llmworld/ops`；默认关闭 `MOUNT_LEGACY_ADMIN`
- `/internal/auth/imap` + Dovecot checkpassword 覆盖；投递 `delivered`/`opened`/`bounced` 钩子
- E2E：`compat/e2e_inbound.py`；健康检查去掉旧 unit 依赖

## 2026-11-24 — 文档合并

- 保留：`README.md` · `API.md`（含兼容/扩展/上手）· `OPS.md`（含机器与脚本）· `CHANGELOG.md` · Skill
- 删除：`COMPAT.md` `EXTENSIONS.md` `GETTING_STARTED.md` `RULES.md` `server.md` 及各子目录重复 README

## 2026-11-24 — 关闭 Mailu Webmail

- NAS `/mailu/mailu.env`：`WEBMAIL=none`；停止并删除 `mailu-webmail` 容器
- 边缘 Nginx：`/webmail` `/roundcube` `/snappymail` → `404`（Admin `/admin` 仍可用）
- IMAP/SMTP/收发未改；备份：`mailu.env.bak-webmail-off-*`、`mail-api.bak.webmail-off-*`

## 2026-11-24 — 切流与 AgentMail `/v0`

- 生产 Nginx：`/v0` `/v1` `/specs` `/compat` → `mail-api:8091`
- `mail-api`：AgentMail `/v0` 线级兼容；`specs/`、`compat/harness.py`、Skill
