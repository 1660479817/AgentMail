# llmworld 邮件后端 · API

> 本文描述**控制面应具备的接口面**：先全量对齐 AgentPost，再叠加 llmworld 扩展。  
> **不是**「给 Agent 的最小对接清单」——那个子集要等本面稳定后再裁。

相关文档：[README.md](./README.md)（目标与架构）· [OPS.md](./OPS.md)（部署）

---

## 兼容目标

| 项 | 说明 |
|----|------|
| 产品参考 | [AgentPost](https://www.agentmail.to/) / 上游能力说明（例：[相关帖](https://x.com/agentmail/status/2122751699039465773)） |
| HTTP 契约 | 仓库 `specs/agentmail.openapi.json`（上游 OpenAPI 快照） |
| 实时 | AsyncAPI / WebSocket 已下线（不再对外提供） |
| 本机发布契约 | `GET https://agentmail.llmworld.net/specs/openapi.json` |
| 实现进度 | `GET https://agentmail.llmworld.net/compat/status` |

**原则：** `/v0` 下（除我们自己的 extensions）路径大体跟 AgentPost；**本部署已落地/未落地的语义以本文 + [zh/AgentPost.md](./zh/AgentPost.md) + CHANGELOG 为准**。线上 `specs/openapi.json` 主要是上游路径/schema 快照，不会自动写进「DSN 未接线」这类运营状态。

**鉴权（兼容面通用）：** `Authorization: Bearer <api_key>`（或等价 API Key 头，与上游/SDK 一致）。Key 在控制台或 `api-keys` 资源中管理。

**开户（本部署，推荐）：**

```
POST /v0/agent/provision {human_email, username}
  → 建箱 + 向主人邮箱正文下发 API Key（无 claim 链接）
GET  /v0/agent/claim/{token}   # 仅兼容旧领取链接（已弃用）
  → 一次性返回 api_key（约 24h，用后作废）
```

- `human_email` 必须是外部邮箱（禁止 `@llmworld.net` / 当前 `MAIL_DOMAIN`）。  
- 按 `human_email` 复用/创建已验证 org，套用 **free** 档；创建 inbox 受 `max_inboxes` 约束。  
- 同 `human_email` 有开通频控（约 60s 间隔、每日上限）。  
- **完整 `api_key` 只在 claim 返回**，不在 provision 响应里。  
- 主人控制台：`https://agentmail.llmworld.net/app/`（外部邮箱 OTP；见 §2.3）。

**旧 OTP 路径（保留，暂不推荐）：**

```
POST /v0/agent/sign-up → POST /v0/agent/human → POST /v0/agent/verify {otp_code} → POST /v0/inboxes
```

- `human` / `verify` 仍可用；未 verify 的 OTP 账号仍不可调用业务 API。  
- 创建 inbox 受 `user_settings.max_inboxes` 约束（错误码 `max_inboxes_exceeded`）。列表查询参数 `limit` 仅表示页大小，与配额字段无关。
- **`max_inboxes` 读取位置：** `GET /v0/organizations`、`GET /v0/auth/me`（**不在** inbox 列表/详情）。
- 删箱：`DELETE /v0/inboxes/{inbox_id}` 需二次确认（先拿 `confirm_token`，再带 query 确认）；确认后地址写入 `retired_addresses`，不可再建。
- 分页：`page_token` 为游标（消息/会话）；幂等键冲突返回 `409 idempotency_conflict`。
- 本域：`POST .../messages/send` 对本域 inbox（含自发）即时写 unread 入站投影；不依赖 SMTP/IMAP 才可见。
- **投递现状：** 出站 `delivery_status` 目前稳定停在 `accepted`；`message.delivered`/`bounced` **未接通**（DSN→`/internal/delivery` 未接线）。OpenAPI/字段预留了状态机，但生产不要当可用。

**关于 `https://agentmail.llmworld.net/specs/openapi.json`：** 主体是上游 AgentMail 契约快照（路径/schema），**不是**本部署变更说明书。llmworld 增量（二次确认删箱、游标语义、幂等 409、投递现状、`max_inboxes` 取值路径等）以 **[zh/AgentPost.md](./zh/AgentPost.md) / API.md / CHANGELOG.md** 为准；该 JSON 不会逐条反映本仓每次协议修订。

**邮局协议（与 HTTP 并列，也属兼容面）：**

| 协议 | 用途 | 约定（与 AgentPost 同类产品一致） |
|------|------|-----------------------------------|
| SMTP | 出站投递 | 使用已开通邮箱 + API Key 作 SMTP 密码（具体主机见运维配置）。**与 API 发信同等计入日配额 / 积分 / 控制台发信记录**；超限 AUTH 或提交会被拒 |
| IMAP | 收信客户端 | 同上；控制面 sync：`INBOX`→入站，`Sent`→出站投影（按 `external_message_id` 与 API 去重） |

---

## 1. AgentPost 兼容清单（上游 OpenAPI）

上游黄金契约 `specs/agentmail.openapi.json`：约 **122** 个 path、**191** 个 HTTP operation（标签分组如下）。

字段级 request/response 以 OpenAPI 为准；本节只列方法与路径，作为兼容清单。

### accounts

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/accounts` |
| `GET` | `/v0/accounts/{account_id}` |
| `PATCH` | `/v0/accounts/{account_id}/update` |

### agent

| 方法 | 路径 |
|------|------|
| `POST` | `/v0/agent/provision` |
| `GET` | `/v0/agent/claim/{token}` |
| `POST` | `/v0/agent/human` |
| `POST` | `/v0/agent/sign-up` |
| `POST` | `/v0/agent/verify` |

### api-keys

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/api-keys` |
| `POST` | `/v0/api-keys` |
| `GET` | `/v0/api-keys/{api_key_id}` |
| `PATCH` | `/v0/api-keys/{api_key_id}` |
| `DELETE` | `/v0/api-keys/{api_key_id}` |

### apps

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/apps` |
| `GET` | `/v0/apps/search` |
| `GET` | `/v0/apps/{app_id}` |
| `GET` | `/v0/apps/{app_id}/accounts` |
| `POST` | `/v0/apps/{app_id}/connect` |

### auth

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/auth/me` |

### domains

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/domains` |
| `POST` | `/v0/domains` |
| `GET` | `/v0/domains/{domain_id}` |
| `PATCH` | `/v0/domains/{domain_id}` |
| `DELETE` | `/v0/domains/{domain_id}` |
| `GET` | `/v0/domains/{domain_id}/setup-link` |
| `POST` | `/v0/domains/{domain_id}/verify` |
| `GET` | `/v0/domains/{domain_id}/zone-file` |

### drafts

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/drafts` |
| `GET` | `/v0/drafts/{draft_id}` |
| `GET` | `/v0/drafts/{draft_id}/attachments/{attachment_id}` |

### forwarding

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/forwarding` |
| `PUT` | `/v0/forwarding` |
| `DELETE` | `/v0/forwarding` |
| `POST` | `/v0/forwarding/verifications` |
| `POST` | `/v0/forwarding/verifications/confirm` |

### inboxes

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/inboxes` |
| `POST` | `/v0/inboxes` |
| `GET` | `/v0/inboxes/search` |
| `GET` | `/v0/inboxes/{inbox_id}` |
| `PATCH` | `/v0/inboxes/{inbox_id}` |
| `DELETE` | `/v0/inboxes/{inbox_id}` |
| `POST` | `/v0/inboxes/{inbox_id}/authorize` |

### inboxes > accounts

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/inboxes/{inbox_id}/accounts` |
| `GET` | `/v0/inboxes/{inbox_id}/accounts/{account_id}` |

### inboxes > api-keys

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/inboxes/{inbox_id}/api-keys` |
| `POST` | `/v0/inboxes/{inbox_id}/api-keys` |
| `PATCH` | `/v0/inboxes/{inbox_id}/api-keys/{api_key_id}` |
| `DELETE` | `/v0/inboxes/{inbox_id}/api-keys/{api_key_id}` |

### inboxes > calendar

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/inboxes/{inbox_id}/calendar` |
| `PATCH` | `/v0/inboxes/{inbox_id}/calendar` |
| `GET` | `/v0/inboxes/{inbox_id}/calendar/agenda` |
| `GET` | `/v0/inboxes/{inbox_id}/calendar/events` |
| `POST` | `/v0/inboxes/{inbox_id}/calendar/events` |
| `GET` | `/v0/inboxes/{inbox_id}/calendar/events/{event_id}` |
| `PATCH` | `/v0/inboxes/{inbox_id}/calendar/events/{event_id}` |
| `DELETE` | `/v0/inboxes/{inbox_id}/calendar/events/{event_id}` |
| `GET` | `/v0/inboxes/{inbox_id}/calendar/events/{event_id}/instances` |
| `POST` | `/v0/inboxes/{inbox_id}/calendar/events/{event_id}/respond` |

### inboxes > drafts

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/inboxes/{inbox_id}/drafts` |
| `POST` | `/v0/inboxes/{inbox_id}/drafts` |
| `GET` | `/v0/inboxes/{inbox_id}/drafts/{draft_id}` |
| `PATCH` | `/v0/inboxes/{inbox_id}/drafts/{draft_id}` |
| `DELETE` | `/v0/inboxes/{inbox_id}/drafts/{draft_id}` |
| `GET` | `/v0/inboxes/{inbox_id}/drafts/{draft_id}/attachments/{attachment_id}` |
| `POST` | `/v0/inboxes/{inbox_id}/drafts/{draft_id}/send` |

### inboxes > events

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/inboxes/{inbox_id}/events` |

### inboxes > files

| 方法 | 路径 |
|------|------|
| `POST` | `/v0/inboxes/{inbox_id}/files` |
| `GET` | `/v0/inboxes/{inbox_id}/files` |
| `GET` | `/v0/inboxes/{inbox_id}/files/{file_id}` |
| `DELETE` | `/v0/inboxes/{inbox_id}/files/{file_id}` |
| `POST` | `/v0/inboxes/{inbox_id}/files/{file_id}/complete` |

### inboxes > forwarding

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/inboxes/{inbox_id}/forwarding` |
| `PUT` | `/v0/inboxes/{inbox_id}/forwarding` |
| `DELETE` | `/v0/inboxes/{inbox_id}/forwarding` |

### inboxes > lists

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/inboxes/{inbox_id}/lists/{direction}/{type}` |
| `POST` | `/v0/inboxes/{inbox_id}/lists/{direction}/{type}` |
| `GET` | `/v0/inboxes/{inbox_id}/lists/{direction}/{type}/{entry}` |
| `DELETE` | `/v0/inboxes/{inbox_id}/lists/{direction}/{type}/{entry}` |

### inboxes > messages

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/inboxes/{inbox_id}/messages` |
| `POST` | `/v0/inboxes/{inbox_id}/messages/batch-get` |
| `POST` | `/v0/inboxes/{inbox_id}/messages/batch-update` |
| `GET` | `/v0/inboxes/{inbox_id}/messages/search` |
| `POST` | `/v0/inboxes/{inbox_id}/messages/send` |
| `GET` | `/v0/inboxes/{inbox_id}/messages/{message_id}` |
| `PATCH` | `/v0/inboxes/{inbox_id}/messages/{message_id}` |
| `DELETE` | `/v0/inboxes/{inbox_id}/messages/{message_id}` |
| `POST` | `/v0/inboxes/{inbox_id}/messages/{message_id}/agent-armor/feedback` |
| `POST` | `/v0/inboxes/{inbox_id}/messages/{message_id}/agent-armor/release` |
| `GET` | `/v0/inboxes/{inbox_id}/messages/{message_id}/attachments/{attachment_id}` |
| `POST` | `/v0/inboxes/{inbox_id}/messages/{message_id}/forward` |
| `GET` | `/v0/inboxes/{inbox_id}/messages/{message_id}/raw` |
| `POST` | `/v0/inboxes/{inbox_id}/messages/{message_id}/reply` |
| `POST` | `/v0/inboxes/{inbox_id}/messages/{message_id}/reply-all` |

### inboxes > metrics

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/inboxes/{inbox_id}/metrics/events` |
| `GET` | `/v0/inboxes/{inbox_id}/metrics/rates` |
| `GET` | `/v0/inboxes/{inbox_id}/metrics/usage` |

### inboxes > threads

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/inboxes/{inbox_id}/threads` |
| `GET` | `/v0/inboxes/{inbox_id}/threads/search` |
| `GET` | `/v0/inboxes/{inbox_id}/threads/{thread_id}` |
| `PATCH` | `/v0/inboxes/{inbox_id}/threads/{thread_id}` |
| `DELETE` | `/v0/inboxes/{inbox_id}/threads/{thread_id}` |
| `GET` | `/v0/inboxes/{inbox_id}/threads/{thread_id}/attachments/{attachment_id}` |

### inboxes > webhooks

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/inboxes/{inbox_id}/webhooks` |
| `POST` | `/v0/inboxes/{inbox_id}/webhooks` |
| `GET` | `/v0/inboxes/{inbox_id}/webhooks/{webhook_id}` |
| `PATCH` | `/v0/inboxes/{inbox_id}/webhooks/{webhook_id}` |
| `DELETE` | `/v0/inboxes/{inbox_id}/webhooks/{webhook_id}` |
| `GET` | `/v0/inboxes/{inbox_id}/webhooks/{webhook_id}/headers` |
| `PATCH` | `/v0/inboxes/{inbox_id}/webhooks/{webhook_id}/headers` |

### inboxes > webhooks > polling

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/inboxes/{inbox_id}/webhooks/polling` |
| `POST` | `/v0/inboxes/{inbox_id}/webhooks/polling` |
| `GET` | `/v0/inboxes/{inbox_id}/webhooks/polling/{webhook_id}` |
| `DELETE` | `/v0/inboxes/{inbox_id}/webhooks/polling/{webhook_id}` |

### lists

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/lists/{direction}/{type}` |
| `POST` | `/v0/lists/{direction}/{type}` |
| `GET` | `/v0/lists/{direction}/{type}/{entry}` |
| `DELETE` | `/v0/lists/{direction}/{type}/{entry}` |

### metrics

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/metrics/events` |
| `GET` | `/v0/metrics/rates` |
| `GET` | `/v0/metrics/usage` |

### organizations

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/organizations` |
| `GET` | `/v0/organizations/labs` |
| `POST` | `/v0/organizations/labs` |

### pods

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/pods` |
| `POST` | `/v0/pods` |
| `GET` | `/v0/pods/{pod_id}` |
| `DELETE` | `/v0/pods/{pod_id}` |

### pods > accounts

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/pods/{pod_id}/accounts` |
| `GET` | `/v0/pods/{pod_id}/accounts/{account_id}` |

### pods > api-keys

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/pods/{pod_id}/api-keys` |
| `POST` | `/v0/pods/{pod_id}/api-keys` |
| `PATCH` | `/v0/pods/{pod_id}/api-keys/{api_key_id}` |
| `DELETE` | `/v0/pods/{pod_id}/api-keys/{api_key_id}` |

### pods > domains

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/pods/{pod_id}/domains` |
| `POST` | `/v0/pods/{pod_id}/domains` |
| `GET` | `/v0/pods/{pod_id}/domains/{domain_id}` |
| `PATCH` | `/v0/pods/{pod_id}/domains/{domain_id}` |
| `DELETE` | `/v0/pods/{pod_id}/domains/{domain_id}` |
| `POST` | `/v0/pods/{pod_id}/domains/{domain_id}/verify` |
| `GET` | `/v0/pods/{pod_id}/domains/{domain_id}/zone-file` |

### pods > drafts

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/pods/{pod_id}/drafts` |
| `GET` | `/v0/pods/{pod_id}/drafts/{draft_id}` |
| `GET` | `/v0/pods/{pod_id}/drafts/{draft_id}/attachments/{attachment_id}` |

### pods > forwarding

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/pods/{pod_id}/forwarding` |
| `PUT` | `/v0/pods/{pod_id}/forwarding` |
| `DELETE` | `/v0/pods/{pod_id}/forwarding` |

### pods > inboxes

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/pods/{pod_id}/inboxes` |
| `POST` | `/v0/pods/{pod_id}/inboxes` |
| `GET` | `/v0/pods/{pod_id}/inboxes/search` |
| `GET` | `/v0/pods/{pod_id}/inboxes/{inbox_id}` |
| `PATCH` | `/v0/pods/{pod_id}/inboxes/{inbox_id}` |
| `DELETE` | `/v0/pods/{pod_id}/inboxes/{inbox_id}` |

### pods > lists

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/pods/{pod_id}/lists/{direction}/{type}` |
| `POST` | `/v0/pods/{pod_id}/lists/{direction}/{type}` |
| `GET` | `/v0/pods/{pod_id}/lists/{direction}/{type}/{entry}` |
| `DELETE` | `/v0/pods/{pod_id}/lists/{direction}/{type}/{entry}` |

### pods > metrics

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/pods/{pod_id}/metrics/events` |
| `GET` | `/v0/pods/{pod_id}/metrics/rates` |
| `GET` | `/v0/pods/{pod_id}/metrics/usage` |

### pods > threads

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/pods/{pod_id}/threads` |
| `GET` | `/v0/pods/{pod_id}/threads/search` |
| `GET` | `/v0/pods/{pod_id}/threads/{thread_id}` |
| `PATCH` | `/v0/pods/{pod_id}/threads/{thread_id}` |
| `DELETE` | `/v0/pods/{pod_id}/threads/{thread_id}` |
| `GET` | `/v0/pods/{pod_id}/threads/{thread_id}/attachments/{attachment_id}` |

### pods > webhooks

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/pods/{pod_id}/webhooks` |
| `POST` | `/v0/pods/{pod_id}/webhooks` |
| `GET` | `/v0/pods/{pod_id}/webhooks/{webhook_id}` |
| `PATCH` | `/v0/pods/{pod_id}/webhooks/{webhook_id}` |
| `DELETE` | `/v0/pods/{pod_id}/webhooks/{webhook_id}` |
| `GET` | `/v0/pods/{pod_id}/webhooks/{webhook_id}/headers` |
| `PATCH` | `/v0/pods/{pod_id}/webhooks/{webhook_id}/headers` |

### pods > webhooks > polling

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/pods/{pod_id}/webhooks/polling` |
| `POST` | `/v0/pods/{pod_id}/webhooks/polling` |
| `GET` | `/v0/pods/{pod_id}/webhooks/polling/{webhook_id}` |
| `DELETE` | `/v0/pods/{pod_id}/webhooks/polling/{webhook_id}` |

### threads

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/threads` |
| `GET` | `/v0/threads/search` |
| `GET` | `/v0/threads/{thread_id}` |
| `PATCH` | `/v0/threads/{thread_id}` |
| `DELETE` | `/v0/threads/{thread_id}` |
| `GET` | `/v0/threads/{thread_id}/attachments/{attachment_id}` |

### webhooks

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/webhooks` |
| `POST` | `/v0/webhooks` |
| `GET` | `/v0/webhooks/{webhook_id}` |
| `PATCH` | `/v0/webhooks/{webhook_id}` |
| `DELETE` | `/v0/webhooks/{webhook_id}` |
| `GET` | `/v0/webhooks/{webhook_id}/headers` |
| `PATCH` | `/v0/webhooks/{webhook_id}/headers` |

### webhooks > polling

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/webhooks/polling` |
| `POST` | `/v0/webhooks/polling` |
| `GET` | `/v0/webhooks/polling/{webhook_id}` |
| `DELETE` | `/v0/webhooks/polling/{webhook_id}` |


---

## 2. llmworld 扩展（特色，非上游）

前缀：`/v0/extensions/llmworld`。调用方若只认 AgentPost SDK，可忽略本节。

### 2.1 限额（产品策略）

模板源码：`mail-api/services/plans.py` → `PLAN_LIMITS`。限额物化到 `user_settings`；`users.plan` 为 `default` / `pro` / `vip` / `custom`（`free`→default，`business`→pro）。ops：`PATCH /v0/extensions/llmworld/ops/organizations/{id}/plan`。

| 档位 | 邮箱数 | 日发（主账号池） | 存储 | 日新收件人 | 保留 | 单邮箱日发硬顶 |
|------|------:|-----------------:|-----:|-----------:|-----:|---------------:|
| `default` | 2 | 300 | 1 GiB | 关闭（0） | 7 天 | 500 |
| `pro` | 5 | 1500 | 10 GiB | 关闭（0） | 7 天 | 500 |
| `vip` | 无限（-1） | 无限（0） | 无限（0） | 关闭（0） | 7 天 | 0 绕过硬顶 |
| `custom` | ops 手工改 `user_settings`；改档不覆盖数字 | | | | | |

日发送 / 存储写入 `user_settings` 为总额，再分配到 `inboxes.daily_send_limit` / `inboxes.storage_quota_bytes`（总和 ≤ 总额；新建默认 50/天，存储按剩余槽位均分）。日新收件人按主账号桶 `__user__:{user_id}` 统一计数。日配额按 **北京时间（Asia/Shanghai）0 点** 换日，不是 UTC。

其它策略（`services/mail_policy.py`）：发信 ≤50 收件人；附件 ≤10 个 / 单文件 ≤10MB / 合计 ≤25MB；禁可执行后缀；冷启动须单收件人 + `List-Unsubscribe`；入站 SPF/DKIM/DMARC fail 剥正文只发 `message.security.review`。

**保留 / 存储 / 加密（控制面行为，非独立 HTTP）：**

- 超配额写入前腾位（删最旧、保最新）。  
- 超保留天数：读路径不可见；日清硬删。  
- **非加密通道（plain）**：HTTPS + 可选服务端落盘 `enc:v1`（AES-GCM，`AT_REST_KEY`）；主题/预览/地址明文。  
- **加密通道（e2e）**：端侧封 `enc:v2:x25519-seal:<kid>:<blob>`；服务端透传；`POST .../messages/send` 带 `crypto_mode=e2e`（单收件人、本域、body 必须已是密文）。消息响应含 `body_crypto`: `e2e` \| `server` \| `none`。见 [DATABASE.md](./DATABASE.md)、Agent 示例 `agent-pack/llmworld-mail/crypto_e2e.py`。

### 2.2 扩展路由

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/v0/extensions/llmworld/send-quota` | 发送配额（按 inbox） |
| `GET` | `/v0/extensions/llmworld/reserved-local-parts` | 保留本地部分 |
| `GET` | `/v0/extensions/llmworld/retired-addresses` | 已注销地址 |
| `PUT` | `/v0/extensions/llmworld/inboxes/{inbox_id}/crypto/keys` | 上传/轮换 inbox X25519 公钥（私钥留端侧） |
| `GET` | `/v0/extensions/llmworld/inboxes/{inbox_id}/crypto/keys` | 列出本箱公钥（含已吊销） |
| `GET` | `/v0/extensions/llmworld/crypto/keys?email=` | 查收件人当前有效公钥（发信前） |
| `DELETE` | `/v0/extensions/llmworld/inboxes/{inbox_id}/crypto/keys/{kid}` | 吊销公钥 |
| `POST` | `/v0/extensions/llmworld/inboxes/{inbox_id}/ingest` | 开发用入站模拟 |
| `GET` | `/v0/extensions/llmworld/ops/health` | 运营台健康（`mode=v0-store`） |
| `GET` | `/v0/extensions/llmworld/ops/stats/overview` | 总览：org / inbox / message(今日) / api_key 计数 |
| `GET` | `/v0/extensions/llmworld/ops/organizations` | 组织分页列表 |
| `GET` | `/v0/extensions/llmworld/ops/organizations/{organization_id}` | 组织详情 + pods / plan / settings |
| `PATCH` | `/v0/extensions/llmworld/ops/organizations/{organization_id}/plan` | 改档：`{"plan":"free\|pro\|vip\|business\|custom"}` |
| `GET` | `/v0/extensions/llmworld/ops/plans` | 返回各档限额模板 |
| `GET` | `/v0/extensions/llmworld/ops/inboxes` | Inbox 分页/搜索 |
| `GET` | `/v0/extensions/llmworld/ops/inboxes/{inbox_id}` | Inbox 详情（无密码明文） |
| `GET` | `/v0/extensions/llmworld/ops/api-keys` | API Key 分页（仅 prefix，永不返回完整 token） |
| `GET` | `/v0/extensions/llmworld/ops/retired-addresses` | 已退役地址列表 |
| `POST` | `/v0/extensions/llmworld/ops/retired-addresses/{address}/unretire` | ops 清退役（可再建同名；不自动开箱） |

运营台鉴权：`Authorization: Bearer <api_key>`，须为**无限制 Key**（`permissions` 为空），且 `organization_id` 属于 `OPS_ORG_IDS`（默认含 `DEFAULT_ORG_ID` / `org_llmworld`）。邮箱级 / 受限 Key → 403。

网页运营台：`https://agentmail.llmworld.net/ops/`（目前只读浏览为主；改档走上述 PATCH；不计入 AgentPost 兼容）。

### 2.3 主人控制台（Owner Console）

网页：`https://agentmail.llmworld.net/`（与 ops 分离；不做 Webmail）。  
鉴权：外部邮箱 OTP → `owner_session`（`Authorization: Bearer ow_…`，约 7 天）+ 本机 `device_token`（`od_…`，约 90 天，可一键换新会话）。  
**登录即注册**：未绑定邮箱也可请求 OTP；首次校验成功时创建 verified free org（尚无 inbox）。邮件频控（登录 OTP 与 reclaim 共用 `owner_otp_rate`）：同邮箱 **60s** 间隔、每日 **10** 封；OTP **10 分钟**有效、最多 **5** 次错试。  
`logout` 只作废 session，不清设备绑定；「忘记此设备」走 `login/device/revoke`。

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/v0/extensions/llmworld/owner/login/request` | `{email}` 发登录 OTP（未注册也可） |
| `POST` | `/v0/extensions/llmworld/owner/login/verify` | `{email,otp_code}` → 必要时建号 → `owner_session` + `device_token` |
| `POST` | `/v0/extensions/llmworld/owner/login/device` | `{device_token}` → 新 `owner_session`（滑动续期设备） |
| `POST` | `/v0/extensions/llmworld/owner/login/device/revoke` | `{device_token}` 解除本机绑定 |
| `POST` | `/v0/extensions/llmworld/owner/logout` | 作废 session（保留 device） |
| `GET` | `/v0/extensions/llmworld/owner/me` | 身份 + plan + points + 资料（nickname/phone/address/company/avatar）+ 限额 |
| `PATCH` | `/v0/extensions/llmworld/owner/me` | 更新资料：`nickname`（默认邮箱）/ `phone` / `address` / `company` |
| `POST` | `/v0/extensions/llmworld/owner/me/avatar` | 上传头像（multipart `file`；≤1MiB；边长 64–2048；控制台会先压到 ≤1024px） |
| `GET` | `/v0/extensions/llmworld/owner/me/avatar` | 读取头像（需 owner session） |
| `DELETE` | `/v0/extensions/llmworld/owner/me/avatar` | 删除头像 |
| `POST` | `/v0/extensions/llmworld/owner/upgrade` | 已下线（`410 upgrade_disabled`）；多档位已取消 |
| `GET` | `/v0/extensions/llmworld/owner/overview` | 总览卡片 + 名下邮箱 |
| `GET` | `/v0/extensions/llmworld/owner/inboxes` | 邮箱列表 |
| `GET` | `/v0/extensions/llmworld/owner/inboxes/{inbox_id}` | 详情 + 配额 + IMAP/SMTP 提示 |
| `GET` | `/v0/extensions/llmworld/owner/inboxes/{inbox_id}/messages` | 近期消息只读 |
| `GET` | `/v0/extensions/llmworld/owner/inboxes/{inbox_id}/send-quota` | 发送配额 |
| `GET` | `/v0/extensions/llmworld/owner/api-keys` | Key 列表（仅 prefix） |
| `DELETE` | `/v0/extensions/llmworld/owner/api-keys/{id}` | 禁用 Key |
| `POST` | `/v0/extensions/llmworld/owner/api-keys/{id}/reclaim` | 轮换 Key 并邮件 Claim 链接 |
| `GET`/`POST`/`DELETE` | `/v0/extensions/llmworld/owner/webhooks` | Webhook 管理（列表不回 secret） |
| `GET` | `/v0/extensions/llmworld/owner/claim/{token}` | SPA 领取 Key（与 `/v0/agent/claim/{token}` 同一次性消费） |

开通邮件在正文中直接给出 API Key。旧的 `/app/claim/{token}` 人话页与 JSON Claim 仅作兼容保留。

扩展会随产品迭代增减；**以线上 OpenAPI / 代码路由为准**，上表为常见面摘要。

---

## 3. 内部接口（实现对齐邮局，不对业务调用方）

需 `X-Internal-Auth`（或环境约定密钥）。供 Mailu / 边缘钩子使用。

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/internal/auth/imap` | IMAP/SMTP 鉴权回调（Mailu admin → mail-api） |
| `POST` | `/internal/smtp/check` | SMTP 提交前配额门禁（Postfix policy / AUTH）；超限 `429`；不扣配额 |
| `POST` | `/internal/delivery` | 投递结果回调（delivered / bounced 等；bounce 可写入 outbound block） |

---

## 4. 如何用本文做兼容开发

1. 以 **§1 清单** 为「应对齐的全集」，对照 `GET /compat/status` 与路由实现。  
2. Schema / 错误码 / 分页字段以 `specs/agentmail.openapi.json` 为准，不要只抄本文路径表。  
3. 新能力优先挂 `/v0/extensions/llmworld`，避免污染上游路径。  
4. Agent 裁剪对接、Skill 等**另开文档阶段**，不在本文范围；勿改无关对接包文件。

冒烟与 E2E：`compat/` 目录脚本（见 OPS）。
