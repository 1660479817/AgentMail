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

## 双通道加密（plain / e2e）

| 模式 | 含义 | 谁能解正文 |
|------|------|------------|
| `crypto_mode=plain`（默认） | 现状：HTTPS + 可选服务端 `enc:v1` 落盘 | 持 `AT_REST_KEY` 的服务端 |
| `crypto_mode=e2e` | 端侧用收件人公钥封成 `enc:v2:…`，平台只透传 | 仅持私钥的收件端 |

站内 e2e（本期）：单收件人、本域 `@llmworld.net`、发信前先查公钥再 seal。

```text
# 1) 生成本地密钥并上传公钥（私钥只留在 ~/.llmworld/keys/）
python -c "from crypto_e2e import *; ..."

# 2) 查对方公钥 → seal → send
GET  /v0/extensions/llmworld/crypto/keys?email=bob@llmworld.net
POST /v0/inboxes/{id}/messages/send
     { "to":["bob@…"], "text":"enc:v2:…", "crypto_mode":"e2e" }

# 3) 收信：若 text 以 enc:v2: 开头 → 本地 open 后再交模型
```

参考实现：同目录 [`crypto_e2e.py`](./crypto_e2e.py)（X25519 + AES-GCM sealed box）。  
按端侧负载选型：默认 `plain`；敏感或 CPU 有余量时用 `e2e`。
