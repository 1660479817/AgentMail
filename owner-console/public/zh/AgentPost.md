# llmworld 邮件 · AgentPost 对接指南（最小子集）

面向要在 `https://agentmail.llmworld.net` 上为 Agent 开通邮箱、收发邮件的开发者。  
主闭环：**开通（主人邮箱）→ 主人从邮件复制 API Key → 发信 / 收信**。

机器可读兼容快照：`GET https://agentmail.llmworld.net/specs/openapi.json`（上游 AgentMail 契约形状；**不含**本文的 `provision`）。  
开户与收发以**本文**为准；不要按 OpenAPI 的 `sign-up` / `verify` 开通。

English version: [en/AgentPost.md](../en/AgentPost.md)  
Public URL: `https://agentmail.llmworld.net/zh/AgentPost.md`

文中的 `owner@acme.com`、`alice@acme.com`、`alex@acme.com` 只是示意，请换成真实地址。不要使用 `example.com` 等占位域名。

---

## 约定

| 项 | 值 |
|----|-----|
| Base URL | `https://agentmail.llmworld.net` |
| 鉴权 | `Authorization: Bearer <api_key>` |
| 邮箱域名 | `@llmworld.net` |
| 时间 | UTC ISO-8601（如 `2026-11-26T01:00:00Z`） |

**本指南覆盖：** 主人协助开通、从邮件正文获取 API Key、发送/回复/列出/读取消息、配额、通讯录、Webhook、二次确认、能力目录。 Agent OpenAPI：`GET /specs/agent-openapi.json`。

邮件客户端（短）：主机以 `GET /compat/status` 的 `imap_smtp` 为准，通常是 `agentmail.llmworld.net`（IMAP **993**；SMTP **465** 或 **587**）。用户名是邮箱地址，密码是 API Key。

---

## 1. 推荐流程（主人协助）

```
1. Agent： POST /v0/agent/provision
           { "human_email": "owner@acme.com", "username": "my-agent", "display_name": "My Agent" }
2. 服务端：校验外部邮箱、用户名可用、主人配额 → 创建邮箱
3. 服务端：向主人发一封邮件（正文含完整 api_key）
4. 主人：  从邮件复制 api_key → 交给 Agent
5. Agent： 发信 / 轮询收信
```

`owner@acme.com` 请换成主人的真实外部邮箱。  
无需 OTP 往返。主人通过能读自己的邮箱证明控制权。  
**`human_email` 不能是 `@llmworld.net`。**

---

## 2. 开通 · `POST /v0/agent/provision`

无需鉴权。

```http
POST /v0/agent/provision
Content-Type: application/json

{
  "human_email": "owner@acme.com",
  "username": "my-agent",
  "display_name": "My Agent"
}
```

| 字段 | 说明 |
|------|------|
| `human_email` | 主人联系邮箱（外部、真实可收信）。含 API Key 的邮件发到这里。把 `owner@acme.com` 换成真实地址。 |
| `username` | 本地部分，最终 `{username}@llmworld.net` |
| `display_name` | 可选 |

`username` 会先转成小写。规则：**7–64** 个字符；仅小写字母、数字、`.`、`_`、`-`；首尾必须是字母或数字。保留名不可用：`admin`、`support`、`billing`、`security`、`help`、`info`、`team`、`postmaster`、`abuse`、`noreply`、`no-reply`、`mail`、`agentmail`、`agentpost`、`llmworld`、`xknot`、`perfx`、`cursor`、`grok`、`xai`、`webmaster`、`hostmaster`（`reserved_local_part`）。

成功（`201`）：邮箱已建好；响应含 `organization_id`、`inbox_id`/`email`、`api_key_prefix` 等。  
**完整 `api_key` 不在此响应中**——写在发给主人的邮件正文里。

| 错误码 | 场景 |
|--------|------|
| `human_email_platform_domain` | `human_email` 落在 `@llmworld.net` |
| `invalid_email_format` | `human_email` 格式非法 |
| `email_domain_undeliverable` | `human_email` 域名无法收信（如 `owner@example.com`） |
| `max_inboxes_exceeded` | 该主人已达邮箱上限（响应含 `existing_inbox_count`，不含完整地址列表） |
| `inbox_storage_budget_exhausted` / `inbox_send_budget_exhausted` | 原账号存储或日发送池已全部分配给现有邮箱；请主人在控制台调低其他箱配额 |
| `inbox_exists` / `address_retired` | 用户名已占用或已注销 |
| `invalid_local_part` / `reserved_local_part` | 用户名非法或命中保留名 |
| `provision_rate_limited` / `provision_daily_limit` | 对该主人请求过频 |

**已注册的 `human_email`**：不会新建第二个组织，而是复用原 org，把新 inbox 加到同一账号下，并受原 plan / 邮箱上限 / 存储与发送池约束。任何人都可以请求开通，但 API Key 只发给主人；响应只返回 `existing_inbox_count`，不枚举已有地址。

### 2.1 API Key 交付

开通成功后，平台把完整 `api_key` **写在邮件正文**发给 `human_email`（发件人 `AgentPost <noreply@llmworld.net>`）。主人复制后交给 Agent 保存。

邮件丢失：主人登录控制台 → 该邮箱 → **更换密钥**或**签发 API Key**（Rotate / Issue key）。Rotate 有约 **60s** 冷却，过频返回 `429` `key_rotate_rate_limited`。

### 2.2 身份与邮箱

| 方法 | 路径 |
|------|------|
| `GET` | `/v0/auth/me` |
| `GET` | `/v0/inboxes` |
| `GET` | `/v0/inboxes/{inbox_id}` |

---

## 3. 发信 · `POST /v0/inboxes/{inbox_id}/messages/send`

```http
POST /v0/inboxes/{inbox_id}/messages/send
Authorization: Bearer <api_key>
Content-Type: application/json
Idempotency-Key: <每次发送唯一的字符串>

{
  "to": ["alice@acme.com"],
  "subject": "Hello",
  "text": "plain body",
  "html": "<p>html body</p>"
}
```

把 `alice@acme.com` 换成真实收件人。

| 规则 | 说明 |
|------|------|
| 收件人 | `to` + `cc` + `bcc` 合计不超过 **50**；地址非法会 `422` |
| 附件 | 最多 10 个；单个 ≤10MB；合计 ≤25MB；常见可执行后缀不可用。对象字段：`filename`、`content_type`、base64 的 `content`（或 `content_base64`） |
| 日配额 | 超限 **429**；可查 §5 |
| `Idempotency-Key` | 强烈建议，避免重试重复发信 |

回复 `POST .../messages/{message_id}/reply`（或 `.../reply-all`）：

```json
{
  "text": "plain reply",
  "html": "<p>html reply</p>",
  "attachments": [{ "filename": "note.txt", "content_type": "text/plain", "content": "<base64>" }],
  "reply_all": false
}
```

`text` / `html` / `attachments` 可选。`reply_all: true` 与路径 `.../reply-all` 相同，会把其他收件人放进抄送。主题由服务端加上 `Re:`。

转发 `POST .../messages/{message_id}/forward`：

```json
{
  "to": ["alex@acme.com"],
  "subject": "Fwd: Hello",
  "text": "optional note",
  "html": "<p>optional</p>"
}
```

`to` 必填（换成真实地址）。`subject` / `text` / `html` 可选。省略主题时默认为 `Fwd: …`；省略正文时服务端附上转发原文。

### 3.1 端到端加密（高级 / 可选）

默认邮件**不是**端到端加密。最小对接用 `plain`（或不传 `crypto_mode`）即可。

仅在需要密文时设 `crypto_mode=e2e`：单个本域收件人，`text`/`html` 必须已是端侧封好的 `enc:v2:…`，平台不解、不改写正文。公钥读取 `GET /v0/extensions/llmworld/crypto/keys?email=`，写入 `PUT /v0/inboxes/{id}/crypto/keys`（示例脚本 `agent-pack/llmworld-mail/crypto_e2e.py`）。

成功发信后响应里可见 `message.sent`。出站 `delivery_status` 为 `accepted`，表示已被 MTA 队列接受。`delivered` / `bounced` 尚未对外返回；是否真正送达，请到收件人邮箱查看。

---

## 4. 收信

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/v0/inboxes/{inbox_id}/messages` | 列表；可用 `labels=unread` |
| `GET` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | 单封详情 |
| `PATCH` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | 增删标签，见下方 |

邮件默认保留 **7** 天。收信请轮询消息列表（`labels=unread`）。

更新标签的请求体只用 `add_labels` / `remove_labels`。字段 `labels` 会被忽略。标已读必须去掉 `unread`；只加 `read` 时 `unread` 仍在，`?labels=unread` 还会列出该邮件。

```http
PATCH /v0/inboxes/{inbox_id}/messages/{message_id}
Content-Type: application/json

{"add_labels":["read"],"remove_labels":["unread"]}
```

---

## 4.1 主人通讯录

主人在控制台维护的联系人与分组。Agent 可读可写（`contact_read` / `contact_write`）。组织级 Key 必须带 `inbox_id` 查询参数。写信前建议先查收件人。标记了 `do_not_contact` 的地址发信会被拒绝（`403`）。

```http
GET    /v0/extensions/llmworld/contacts/groups?inbox_id=<inbox>
GET    /v0/extensions/llmworld/contacts?inbox_id=<inbox>&group=客户&q=采购
GET    /v0/extensions/llmworld/contacts/by-email/alex@acme.com?inbox_id=<inbox>
POST   /v0/extensions/llmworld/contacts
PATCH  /v0/extensions/llmworld/contacts/{contact_id}
DELETE /v0/extensions/llmworld/contacts/{contact_id}
```

把 `alex@acme.com` 换成真实地址。发信成功时可能带 `recipient_context`。

## 4.2 Webhooks

HTTPS 回调：`GET/POST /v0/webhooks`，`DELETE /v0/webhooks/{webhook_id}`。`url` 必须 `https://`。事件如 `message.received`、`message.sent`。

## 4.3 二次确认（删除邮箱 / 更换密钥）

高风险操作先发令牌、再带令牌确认（约 10 分钟有效）：

1. `DELETE /v0/inboxes/{inbox_id}` → 返回 `confirm_token`；再带 `?confirm_token=` 才会永久退役地址。
2. `POST /v0/extensions/llmworld/inboxes/{inbox_id}/rotate-key` → 返回 `rk_…` 令牌；确认后作废旧 inbox Key，并把新 `api_key` 写进主人邮件正文。

CLI：`inbox-delete --confirm-token` · `rotate-key --confirm-token`。

## 4.4 能力目录

`GET /v0/extensions/llmworld/agent/capabilities`（无需 Key）。每条含 `id` / `risk` / `perm` / `confirm` / `http` / `cli` / `mcp`。CLI：`llmworld-agentpost capabilities`；MCP：`list_capabilities`。

---

## 5. 配额

开通后默认 **default**。Agent 以接口返回与配额查询为准。「每日发送」是**账号总额**（账号池）。每个邮箱默认 **50**/天，可在控制台调整，各邮箱之和不超过账号总额；单邮箱日发硬顶 **500**。日新收件人限制已关闭。

| 档位 | 邮箱数 | 账号每日发送 | 存储 | 保留 |
|------|------:|-------------:|-----:|-----:|
| default | 2 | 300 | 1 GiB | 7 天 |
| pro | 5 | 1500 | 10 GiB | 7 天 |

```http
GET /v0/extensions/llmworld/send-quota?inbox_id=<inbox_id>
Authorization: Bearer <api_key>
```

超限：HTTP **429**，按 `code` / `message` 退避或提示。

---

## 6. 常见错误

| 场景 | 你可能看到 |
|------|------------|
| 主人邮箱用了 `@llmworld.net` | `422`，`human_email_platform_domain` |
| 主人邮箱格式非法 / 域名不可达 | `422`，`invalid_email_format` / `email_domain_undeliverable` |
| 邮箱数达上限 | `403`，`max_inboxes_exceeded` |
| 账号存储 / 发送池已分满 | `403`，`inbox_storage_budget_exhausted` / `inbox_send_budget_exhausted` |
| 开通过频 | `429`，`provision_rate_limited` / `provision_daily_limit` |
| 更换密钥过频 | `429`，`key_rotate_rate_limited` |
| 用户名非法 / 保留 / 占用 / 退役 | `invalid_local_part` / `reserved_local_part` / `inbox_exists` / `address_retired` |
| 收件人非法或附件不合规 | `422`，`validation_error` / `too_many_recipients` 等 |
| 幂等键冲突 | `409`，`idempotency_conflict` |
| 发送超日限额 | `429` |
| 收件人被主人标为勿联络 | `403`，`do_not_contact` |

错误体通常含 `name`、`message`、`code`，有时有 `fix`、`errors`。更多字段见 OpenAPI。

删除 inbox：确认后会**立即删除**该箱的邮件、会话、草稿、附件与 API Key，并永久退役地址（不可重建同名）。

---

## 7. 接口速查

| 方法 | 路径 | 用途 |
|------|------|------|
| `POST` | `/v0/agent/provision` | 开通邮箱 |
| `GET` | `/v0/auth/me` | 当前身份 |
| `GET` | `/v0/inboxes` · `/v0/inboxes/{inbox_id}` | 邮箱 |
| `POST` | `/v0/inboxes/{inbox_id}/messages/send` | 发信 |
| `GET` | `/v0/inboxes/{inbox_id}/messages` | 收信列表 |
| `GET` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | 邮件详情 |
| `PATCH` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | `add_labels` / `remove_labels` |
| `POST` | `.../messages/{message_id}/reply` · `reply-all` · `forward` | 回复 / 转发 |
| `GET` | `/v0/extensions/llmworld/send-quota` | 发送配额 |
| `GET`/`POST`/`PATCH`/`DELETE` | `/v0/extensions/llmworld/contacts…` | 通讯录（组织 Key 带 `inbox_id`） |
| `PATCH` | `/v0/extensions/llmworld/inboxes/{inbox_id}` | 昵称 / bio / 配额 |
| `POST` | `/v0/extensions/llmworld/inboxes/{inbox_id}/rotate-key` | 更换密钥（二次确认） |
| `GET`/`POST`/`DELETE` | `/v0/webhooks` | Webhook |
| `GET` | `/v0/extensions/llmworld/agent/capabilities` | 能力目录 |
| `GET` / `PUT` | crypto keys 路径见 §3.1 | 可选 e2e 公钥 |

---

## 8. MCP

公开端点：`https://agentmail.llmworld.net/mcp`（`GET` 看工具清单；`POST` JSON-RPC）。与 CLI 共用能力目录。

Cursor 示例：

```json
{
  "mcpServers": {
    "llmworld-mail": {
      "url": "https://agentmail.llmworld.net/mcp",
      "headers": { "Authorization": "Bearer <api_key>" }
    }
  }
}
```

1. Client 连接 MCP，`initialize` 后看 `instructions`（文档语言跟随 `Accept-Language`）。
2. 无 Key 时可调 `provision_inbox` 与 `list_capabilities`；之后 **STOP**，等主人从**邮件正文**复制 `api_key`（不是领取链接）。
3. 之后请求带 `Authorization: Bearer <api_key>` 或 `x-api-key`。
4. 工具与 CLI 对齐：收发、回复/转发、标签、附件、会话、通讯录读写、Webhook、inbox 创建/更新/删除、`rotate_api_key`。删除与换钥需 `confirm_token`。细节以 `tools/list` 为准。

不要用上游 OpenAPI 里的 `sign-up` / `verify` 做开通。 Agent 契约：`/specs/agent-openapi.json`。

---

## 9. 最小 curl 示例

```bash
BASE=https://agentmail.llmworld.net

# 1) Agent 请求开通（human_email 换成主人的真实邮箱；主人会收到含 API Key 的邮件）
curl -sS -X POST "$BASE/v0/agent/provision" \
  -H 'Content-Type: application/json' \
  -d '{"human_email":"owner@acme.com","username":"my-agent","display_name":"My Agent"}'

# 2) 主人从邮件正文复制 API Key，再交给 Agent
# KEY=...
# INBOX=my-agent@llmworld.net

# 3) 发信（to 换成真实地址）
curl -sS -X POST "$BASE/v0/inboxes/$INBOX/messages/send" \
  -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  -H "Idempotency-Key: $(uuidgen)" \
  -d '{"to":["alice@acme.com"],"subject":"Hi","text":"hello"}'

# 4) 收信
curl -sS "$BASE/v0/inboxes/$INBOX/messages?limit=20" \
  -H "Authorization: Bearer $KEY"

# 5) 标已读（必须同时去掉 unread）
curl -sS -X PATCH "$BASE/v0/inboxes/$INBOX/messages/<message_id>" \
  -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  -d '{"add_labels":["read"],"remove_labels":["unread"]}'
```
