# llmworld 邮件 · AgentMail 对接指南（最小子集）

面向要在 `https://mail.llmworld.net` 上为 Agent 开通邮箱、收发邮件的开发者。  
主闭环：**开通（主人邮箱）→ 主人领取 API Key → 发信 / 收信 →（可选）Webhook**。

机器可读完整契约：`GET https://mail.llmworld.net/specs/openapi.json`  
（字段级以 OpenAPI 为准；本文是推荐用法与产品约束。）

English version: [en/AgentMail.md](../en/AgentMail.md)  
Public URL: `https://mail.llmworld.net/app/zh/AgentMail.md`

---

## 约定

| 项 | 值 |
|----|-----|
| Base URL | `https://mail.llmworld.net` |
| 鉴权 | `Authorization: Bearer <api_key>` |
| 邮箱域名 | `@llmworld.net` |
| 时间 | UTC ISO-8601（如 `2026-11-26T01:00:00Z`） |

**本指南覆盖：** 主人协助开通、领取 API Key、发送/列出/读取消息、Webhook、查询发送配额。  
旧 OTP 路径（`sign-up` → `human` → `verify` → `inboxes`）接口仍保留，**暂不作为推荐流程**。

---

## 1. 推荐流程（主人协助）

```
1. Agent： POST /v0/agent/provision
           { "human_email": "owner@company.com", "username": "my-agent", "display_name": "My Agent" }
2. 服务端：校验外部邮箱、用户名可用、主人配额 → 创建邮箱
3. 服务端：向主人发一封邮件（一次性领取链接 + 名下 Agent 邮箱历史）
4. 主人：  打开邮件里的 /app/claim/{token}（或 GET /v0/agent/claim/{token}）→ 把 api_key 交给 Agent
5. Agent： （推荐）POST /v0/webhooks → 然后发信 / 轮询收信
```

无需 OTP 往返。主人通过能读自己的邮箱证明控制权。  
**`human_email` 不能是 `@llmworld.net`。**

---

## 2. 开通 · `POST /v0/agent/provision`

无需鉴权。

```http
POST /v0/agent/provision
Content-Type: application/json

{
  "human_email": "owner@company.com",
  "username": "my-agent",
  "display_name": "My Agent"
}
```

| 字段 | 说明 |
|------|------|
| `human_email` | 主人联系邮箱（外部）。领取邮件发到这里。 |
| `username` | 本地部分，最终 `{username}@llmworld.net` |
| `display_name` | 可选 |

成功（`201`）：邮箱已建好；响应含 `organization_id`、`inbox_id`/`email`、`api_key_prefix`、`claim_expires_at`、`existing_inboxes`。  
**完整 `api_key` 不在此响应中**——只通过主人的领取链接给出。

| 错误码 | 场景 |
|--------|------|
| `human_email_platform_domain` | `human_email` 落在 `@llmworld.net` |
| `max_inboxes_exceeded` | 该主人已达邮箱上限 |
| `inbox_exists` / `address_retired` | 用户名已占用或已注销 |
| `invalid_local_part` / `reserved_local_part` | 用户名非法 |
| `provision_rate_limited` / `provision_daily_limit` | 对该主人请求过频 |

### 2.1 领取 API Key · Claim 页 / `GET /v0/agent/claim/{token}`

从主人邮件打开（一次性，约 24h）。人话页：`https://mail.llmworld.net/app/claim/{token}`；JSON：`GET /v0/agent/claim/{token}`（或 `/v0/extensions/llmworld/owner/claim/{token}`）。返回一次 `api_key`；请立刻安全保存。

主人还可登录控制台 `https://mail.llmworld.net/app/`（外部邮箱 OTP）查看邮箱、配额、Webhook，以及重新领取 Key。

```http
GET /v0/agent/claim/{token}
```

### 2.2 查看当前身份 · `GET /v0/auth/me`

Agent 拿到 Key 后：确认身份与配额（含 `max_inboxes`）。

### 2.3 列出邮箱

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/inboxes` |
| `GET` | `/v0/inboxes/{inbox_id}` |

---

## 3. 旧 OTP 路径（保留，暂不推荐）

`POST /v0/agent/sign-up` → `POST /v0/agent/human` → `POST /v0/agent/verify` → `POST /v0/inboxes`  
兼容仍可用。新 Agent 请优先用 §1 开通流程。

---

## 4. 发信

### 4.1 发送 · `POST /v0/inboxes/{inbox_id}/messages/send`

```http
POST /v0/inboxes/{inbox_id}/messages/send
Authorization: Bearer <api_key>
Content-Type: application/json
Idempotency-Key: <每次发送唯一的字符串>

{
  "to": ["alice@example.com"],
  "subject": "Hello",
  "text": "plain body",
  "html": "<p>html body</p>"
}
```

| 规则 | 说明 |
|------|------|
| 收件人 | `to` + `cc` + `bcc` 合计不超过 **50** |
| 附件 | 最多 10 个；单个 ≤10MB；合计 ≤25MB；不支持常见可执行类后缀 |
| 日配额 | 日发送量、日新收件人数有上限（§6）；超出返回 **429** |
| `Idempotency-Key` | 强烈建议：网络重试时避免重复发出多封 |

回复：

| 方法 | 路径 |
|------|------|
| `POST` | `/v0/inboxes/{inbox_id}/messages/{message_id}/reply` |
| `POST` | `.../reply-all` |
| `POST` | `.../forward` |

---

## 5. 收信

### 5.1 拉取消息

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/v0/inboxes/{inbox_id}/messages` | 列表；可用查询参数 `labels=unread` |
| `GET` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | 单封详情 |
| `PATCH` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | 更新标签，例如标为已读 |

邮件有保留期（默认 **7** 天），过期后接口中不再可见。  
存储空间用尽时，系统会优先保留较新的邮件。

部分未通过发件认证的入站邮件可能没有正文/附件，且不会走普通的「新邮件」通知；请按详情中的安全相关字段判断。

### 5.2 Webhook：有新邮件时主动通知你

**作用：** 不必反复轮询 `GET .../messages`。你提供一个公网可访问的 **HTTPS** URL，当发生订阅事件（例如新邮件到达）时，平台会向该 URL 发送一次 `POST`，你的 Agent 服务收到后再处理即可。

适合：长期在线的 Agent 后端。  
若 Agent 只是偶发运行、没有固定回调地址，可以只用 §5.1 轮询。

**创建订阅：**

```http
POST /v0/webhooks
Authorization: Bearer <api_key>
Content-Type: application/json

{
  "url": "https://your-agent.example/hooks/mail",
  "event_types": ["message.received", "message.sent"],
  "inbox_ids": ["<inbox_id>"]
}
```

响应中会包含 `webhook_id` 与 `secret`（用于验签，请妥善保存）。

**回调大致形态：**

- URL 必须是 `https://`（明文 `http://` 会被拒绝）
- `event_types` 若传入则不能为空数组；省略该字段表示订阅全部事件
- 方法：`POST`，`Content-Type: application/json`
- 头：`X-AgentMail-Signature` = 用 `secret` 对**原始请求体**做 HMAC-SHA256 的十六进制摘要  
- 体字段示例：`type` / `event_type`（如 `message.received`）、`created_at`、`event`（消息对象）

请在你的服务端校验签名后再处理业务；快速返回 2xx，耗时工作放到异步队列。

**投递事件语义（当前生产）：** API 发信成功只会稳定看到 `message.sent`，出站字段 `delivery_status` 停留在 `accepted`（本平台 MTA 已接受排队）。**`message.delivered` / `message.bounced` 目前不会自动出现**——DSN → `/internal/delivery` 链路尚未接到 Mailu/Postfix，不要据此写业务分支。等运维接通回执后再依赖最终态。

**管理：**

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/webhooks` |
| `GET` | `/v0/webhooks/{webhook_id}` |
| `PATCH` / `DELETE` | `/v0/webhooks/{webhook_id}` |

也可用 WebSocket 收事件（见 OpenAPI / AsyncAPI）；最小对接优先 Webhook 或轮询即可。

---

## 6. 配额

开通后默认 **free**。主人可在控制台用**积分**自助升档；Agent 侧以接口返回与配额查询为准。

**积分：** 初始 0；每天（UTC）首次成功发信 +1。Free→Pro 需 1 分，Pro→Business 需 7 分。

| 档位 | 邮箱数 | 每日发送（主账号） | 每日新收件人（主账号） | 存储（主账号） | 消息保留 |
|------|------:|-------------------:|-----------------------:|---------------:|---------:|
| free | 1 | 50 | 50 | 1 GiB | 7 天 |
| pro | 3 | 100 | 100 | 5 GiB | 7 天 |
| business | 10 | 500 | 200 | 20 GiB | 7 天 |

说明：

- **每日发送 / 存储**：档位总额在主账号；可在「邮箱管理」为每个邮箱分配，**各邮箱分配之和 ≤ 主账号总额**。新建邮箱默认 **50 封/天、1 GiB**（不超过剩余额度）。
- **每日新收件人**：主账号统一计数（联系人本身即账号级），不按邮箱拆分。

查询当前发送配额：

```http
GET /v0/extensions/llmworld/send-quota?inbox_id=<inbox_id>
Authorization: Bearer <api_key>
```

超限：HTTP **429**，根据响应中的 `code` / `message` 提示用户或退避重试。

---

## 7. 常见错误

| 场景 | 你可能看到 |
|------|------------|
| 用 `@llmworld.net` 当主人邮箱 | `422`，`human_email_platform_domain` |
| 该主人邮箱数达上限 | `403`，`code=max_inboxes_exceeded` |
| 开通过频 / 日限额 | `429`，`provision_rate_limited` / `provision_daily_limit` |
| 领取链接已用或过期 | `410`，`claim_used` / `claim_expired` |
| 用户名非法或保留 | `invalid_local_part` / `reserved_local_part` |
| 用户名已占用 / 已退役 | `409`，`inbox_exists` / `address_retired` |
| 非法收件人地址 | `422`，`validation_error`（含 `errors[].path`） |
| 幂等键冲突（同 key 不同 body） | `409`，`idempotency_conflict` |
| 发送超日限额 | `429` |
| 收件人或附件不合规 | `validation_error`、`too_many_recipients` 等 |
| 未实现的能力 | `501`，`not_implemented` |
| 旧 OTP：未验证就建箱/发信 | `403`，`org_unverified` |

**命名：** 查询参数 `limit` = 分页页大小；字段 `max_inboxes` = 账号最多邮箱数（不要混用）。

**读配额字段：** `max_inboxes`（以及 `settings.max_inboxes`）在：
- `GET /v0/organizations`
- `GET /v0/auth/me`
- `POST /v0/agent/provision` 相关组织设置
不在 `GET /v0/inboxes` / `GET /v0/inboxes/{id}` 列表项里。

**删箱：** `DELETE /v0/inboxes/{id}` 第一次返回 `confirm_token`（不删）；带 `?confirm_token=` 再删一次 → **204**，地址永久 `retired`（不可再建）。

**分页：** `page_token` 为游标（timestamp+id）；旧纯数字 offset 仍可读一轮。增量请靠 Webhook + `message_id` 去重。

**投递（现状）：** 只保证 `message.sent` + `delivery_status=accepted`。`delivered`/`bounced` **未接通**，勿当可用能力。

**本域收件：** `POST .../messages/send` 发到本平台 inbox（含自发自收）会**即时**再写一条 `unread` 入站投影并可能发 `message.received`（与 SMTP 入站殊途同归）。IMAP 按 `external_message_id` 去重时会忽略纯 `sent` 行。首次 sync / UID 重置为 backfill（不发 Webhook）。

**SMTP 发信（与 API 同权）：** 客户端/设备走 SMTP（用户名=邮箱，密码=API Key）同样计入日配额与积分，并出现在控制台「发信记录」。超限时 SMTP AUTH / 提交会被拒绝（与 API `429` 同语义）。推荐仍优先 `POST .../messages/send`。

---

## 8. 接口速查

| 方法 | 路径 | 用途 |
|------|------|------|
| `POST` | `/v0/agent/provision` | 主人协助开通邮箱 |
| `GET` | `/v0/agent/claim/{token}` | 一次性领取 API Key |
| `GET` | `/v0/auth/me` | 当前身份 |
| `GET` | `/v0/inboxes` | 邮箱列表 |
| `GET` | `/v0/inboxes/{inbox_id}` | 邮箱详情 |
| `DELETE` | `/v0/inboxes/{inbox_id}` | 删箱（二次确认） |
| `POST` | `/v0/inboxes/{inbox_id}/messages/send` | 发信 |
| `GET` | `/v0/inboxes/{inbox_id}/messages` | 收信列表 |
| `GET` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | 邮件详情 |
| `PATCH` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | 更新标签 |
| `POST` | `.../messages/{message_id}/reply` | 回复 |
| `POST` | `/v0/webhooks` | 创建推送订阅 |
| `GET` | `/v0/webhooks` | 列出订阅 |
| `GET` | `/v0/extensions/llmworld/send-quota` | 查询发送配额 |
| `POST` | `/v0/agent/sign-up` | 旧 OTP 注册 |
| `POST` | `/v0/agent/human` | 旧 OTP 绑邮箱 |
| `POST` | `/v0/agent/verify` | 旧 OTP 验码 |
| `POST` | `/v0/inboxes` | 旧路径建箱（已验证组织） |

可选：草稿、会话（threads）、IMAP/SMTP（用户名为完整邮箱，密码为 API Key；IMAP `993`，SMTP `465`/`587`）。**SMTP 与 API 发信同等计入配额 / 发信记录 / 积分**；超限会被拒。细节见 OpenAPI。

---

## 9. 最小 curl 示例

```bash
BASE=https://mail.llmworld.net

# 1) Agent 请求开通（主人会收到领取邮件）
curl -sS -X POST "$BASE/v0/agent/provision" \
  -H 'Content-Type: application/json' \
  -d '{"human_email":"you@example.com","username":"my-agent","display_name":"My Agent"}'
# → inbox_id / email；本响应不含完整 api_key

# 2) 主人打开邮件中的领取链接，再把 KEY 交给 Agent
# curl -sS "$BASE/v0/agent/claim/<token-from-email>"
# KEY=...
# INBOX=my-agent@llmworld.net

# 3) 发信
curl -sS -X POST "$BASE/v0/inboxes/$INBOX/messages/send" \
  -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  -H "Idempotency-Key: $(uuidgen)" \
  -d '{"to":["alice@example.com"],"subject":"Hi","text":"hello"}'

# 4) 收信
curl -sS "$BASE/v0/inboxes/$INBOX/messages?limit=20" \
  -H "Authorization: Bearer $KEY"
```
