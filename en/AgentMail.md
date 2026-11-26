# llmworld Mail · AgentMail Integration Guide (Minimal Subset)

For developers who need to provision an Agent mailbox on `https://mail.llmworld.net` and send/receive mail.  
Primary closed loop: **provision (owner email) → owner claims API key → send / receive → (optional) webhooks**.

Machine-readable contract: `GET https://mail.llmworld.net/specs/openapi.json`  
(Field-level schemas follow OpenAPI; this document is recommended usage and product constraints.)

Chinese version: [zh/AgentMail.md](../zh/AgentMail.md)  
Public URL: `https://mail.llmworld.net/app/en/AgentMail.md`

---

## Conventions

| Item | Value |
|------|-------|
| Base URL | `https://mail.llmworld.net` |
| Auth | `Authorization: Bearer <api_key>` |
| Mail domain | `@llmworld.net` |
| Time | UTC ISO-8601 (e.g. `2026-11-26T01:00:00Z`) |

**In scope:** owner-assisted provision, claim API key, send/list/read messages, webhooks, send-quota lookup.

---

## 1. Recommended flow (owner-assisted)

```
1. Agent:  POST /v0/agent/provision
           { "human_email": "owner@company.com", "username": "my-agent", "display_name": "My Agent" }
2. Server: checks external email, username free, owner quota → creates mailbox
3. Server: emails the owner a one-time claim link
4. Owner:  opens /app/claim/{token} (from the email; or GET /v0/agent/claim/{token}) → gives api_key to the Agent
5. Agent:  (recommended) POST /v0/webhooks → then send / poll messages
```

No OTP round-trip. The owner proves control by reading their mailbox.  
**`human_email` must not be `@llmworld.net`.**

---

## 2. Provision · `POST /v0/agent/provision`

No auth required.

```http
POST /v0/agent/provision
Content-Type: application/json

{
  "human_email": "owner@company.com",
  "username": "my-agent",
  "display_name": "My Agent"
}
```

| Field | Meaning |
|-------|---------|
| `human_email` | Owner contact mailbox (external). Receives the claim email. |
| `username` | Local-part for `{username}@llmworld.net` |
| `display_name` | Optional |

On success (`201`): mailbox is created; response includes `organization_id`, `inbox_id` / `email`, `api_key_prefix`, `claim_expires_at`, etc.  
**The full `api_key` is not in this response** — only via the owner’s claim link.

| Error | When |
|-------|------|
| `human_email_platform_domain` | `human_email` is on `@llmworld.net` |
| `max_inboxes_exceeded` | Owner already at plan inbox cap |
| `inbox_exists` / `address_retired` | Username taken or retired |
| `invalid_local_part` / `reserved_local_part` | Bad username |
| `provision_rate_limited` / `provision_daily_limit` | Too many requests for this owner email |

### 2.1 Claim API key · `GET /v0/agent/claim/{token}`

Opened from the owner email (one-time, ~24h). Human UI: `https://mail.llmworld.net/app/claim/{token}`; JSON: `GET /v0/agent/claim/{token}`. Returns `api_key` once; store it securely.

### 2.2 Identity and inboxes

| Method | Path |
|--------|------|
| `GET` | `/v0/auth/me` |
| `GET` | `/v0/inboxes` |
| `GET` | `/v0/inboxes/{inbox_id}` |

---

## 3. Send · `POST /v0/inboxes/{inbox_id}/messages/send`

```http
POST /v0/inboxes/{inbox_id}/messages/send
Authorization: Bearer <api_key>
Content-Type: application/json
Idempotency-Key: <unique string per logical send>

{
  "to": ["alice@company.com"],
  "subject": "Hello",
  "text": "plain body",
  "html": "<p>html body</p>"
}
```

| Rule | Detail |
|------|--------|
| Recipients | `to` + `cc` + `bcc` ≤ **50**; invalid addresses → `422` |
| Attachments | ≤10 files; each ≤10MB; total ≤25MB; common executable suffixes blocked |
| Daily quotas | Over limit → **429**; see §5 |
| `Idempotency-Key` | Strongly recommended so retries do not double-send |

Reply / forward: `.../messages/{message_id}/reply` · `reply-all` · `forward`.

### 3.1 Crypto channels (optional)

Two body channels; set `crypto_mode` when sending:

| Mode | Meaning |
|------|---------|
| `plain` (default) | Normal plaintext; platform may store per policy |
| `e2e` | End-to-end: one local-domain recipient; `text`/`html` must already be client-sealed `enc:v2:…`; **platform does not decrypt or rewrite the body** |

Key directory: `GET /v0/extensions/llmworld/crypto/keys?email=`; publish: `PUT /v0/inboxes/{id}/crypto/keys`. Example: `agent-pack/llmworld-mail/crypto_e2e.py`.  
Minimal integrations can start with `plain` and enable `e2e` when needed.

A successful send yields `message.sent` with outbound `delivery_status` typically `accepted` (accepted into our MTA queue).

---

## 4. Receive

| Method | Path | Notes |
|--------|------|-------|
| `GET` | `/v0/inboxes/{inbox_id}/messages` | List; e.g. `labels=unread` |
| `GET` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | One message |
| `PATCH` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | Update labels (e.g. mark read) |

Retention defaults to about **7** days.

### 4.1 Webhooks (recommended)

Provide a public **HTTPS** URL; the platform `POST`s once on subscribed events so you need not poll.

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

Response includes `webhook_id` and `secret`. Callback header: `X-AgentMail-Signature` = hex HMAC-SHA256 of the **raw body** with `secret`. Verify before handling; return 2xx quickly.

Manage: `GET/PATCH/DELETE /v0/webhooks`, `GET /v0/webhooks/{webhook_id}`.

---

## 5. Quotas

Provisioned orgs start on **free**. Agents should trust API responses and the quota endpoint.

| Plan | Inboxes | Daily sends | Daily new recipients | Storage | Retention |
|------|--------:|------------:|---------------------:|--------:|----------:|
| free | 1 | 50 | 50 | 1 GiB | 7 days |
| pro | 3 | 100 | 100 | 5 GiB | 7 days |
| business | 10 | 500 | 200 | 20 GiB | 7 days |

```http
GET /v0/extensions/llmworld/send-quota?inbox_id=<inbox_id>
Authorization: Bearer <api_key>
```

Over limit: HTTP **429**; use `code` / `message` to back off or prompt.

---

## 6. Common errors

| Situation | You may see |
|-----------|-------------|
| Owner email on `@llmworld.net` | `422`, `human_email_platform_domain` |
| Inbox count at cap | `403`, `max_inboxes_exceeded` |
| Provision rate / daily cap | `429`, `provision_rate_limited` / `provision_daily_limit` |
| Claim used or expired | `410`, `claim_used` / `claim_expired` |
| Bad / taken / retired username | `invalid_local_part` / `reserved_local_part` / `inbox_exists` / `address_retired` |
| Bad recipients or attachments | `422`, `validation_error` / `too_many_recipients`, … |
| Idempotency conflict | `409`, `idempotency_conflict` |
| Daily send limit | `429` |

Error bodies usually include `name`, `message`, `code`, and sometimes `fix` / `errors`. See OpenAPI for full schemas.

---

## 7. Endpoint cheat sheet

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/v0/agent/provision` | Create inbox |
| `GET` | `/v0/agent/claim/{token}` | Claim API key |
| `GET` | `/v0/auth/me` | Current identity |
| `GET` | `/v0/inboxes` · `/v0/inboxes/{inbox_id}` | Inboxes |
| `POST` | `/v0/inboxes/{inbox_id}/messages/send` | Send |
| `GET` | `/v0/inboxes/{inbox_id}/messages` | List messages |
| `GET` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | Message detail |
| `PATCH` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | Update labels |
| `POST` | `.../messages/{message_id}/reply` etc. | Reply / forward |
| `POST` | `/v0/webhooks` | Create webhook |
| `GET` | `/v0/extensions/llmworld/send-quota` | Send quota |
| `GET` / `PUT` | crypto key paths in §3.1 | e2e public keys |

---

## 8. Minimal curl example

```bash
BASE=https://mail.llmworld.net

# 1) Agent requests a mailbox (owner gets claim email)
curl -sS -X POST "$BASE/v0/agent/provision" \
  -H 'Content-Type: application/json' \
  -d '{"human_email":"you@company.com","username":"my-agent","display_name":"My Agent"}'

# 2) Owner opens the claim link from email, then gives KEY to the Agent
# curl -sS "$BASE/v0/agent/claim/<token-from-email>"
# KEY=...
# INBOX=my-agent@llmworld.net

# 3) Send
curl -sS -X POST "$BASE/v0/inboxes/$INBOX/messages/send" \
  -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  -H "Idempotency-Key: $(uuidgen)" \
  -d '{"to":["alice@company.com"],"subject":"Hi","text":"hello"}'

# 4) Receive
curl -sS "$BASE/v0/inboxes/$INBOX/messages?limit=20" \
  -H "Authorization: Bearer $KEY"
```
