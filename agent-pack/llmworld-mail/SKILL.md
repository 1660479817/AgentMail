---
name: llmworld-mail
description: >-
  对接 llmworld 邮件 API（/v0）：主人协助开通、领取 API Key、发信、收信、Webhook。
  Base URL https://mail.llmworld.net。用户提到 llmworld 邮件、mail.llmworld.net、
  AgentMail、/v0/agent/provision、/v0/inboxes 时使用本技能。
---

# llmworld 邮件（Agent）

完整对接说明：[zh/AgentMail.md](../../zh/AgentMail.md)（中文） / [en/AgentMail.md](../../en/AgentMail.md)（English）  
公网：`https://mail.llmworld.net/app/zh/AgentMail.md` · `https://mail.llmworld.net/app/en/AgentMail.md`  
OpenAPI：`https://mail.llmworld.net/specs/openapi.json`

## 认证

`Authorization: Bearer <api_key>`  
完整 `api_key` 只在主人打开 `/app/claim/{token}`（或 `GET /v0/agent/claim/{token}`）时返回一次，必须安全保存。

## 流程（推荐）

```
POST /v0/agent/provision {human_email, username}
→ 主人打开邮件中的 claim 链接拿到 api_key
→（推荐）POST /v0/webhooks → send / GET messages
```

`human_email` 须为外部邮箱（禁止 `@llmworld.net`）。旧 OTP（`sign-up` → `human` → `verify` → `inboxes`）接口仍在，暂不推荐。

## 收发

- 发：`POST /v0/inboxes/{id}/messages/send`（建议 `Idempotency-Key`）
- 收：`GET .../messages`，或 Webhook 推送 `message.received`（校验 `X-AgentMail-Signature`）
- 配额：`GET /v0/extensions/llmworld/send-quota?inbox_id=`；超限 429
