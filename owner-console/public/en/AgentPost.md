# llmworld Mail · AgentPost Integration Guide (Minimal Subset)

For developers who need to provision an Agent mailbox on `https://agentmail.llmworld.net` and send/receive mail.  
Primary closed loop: **provision (owner email) → owner emails API key → send / receive**.

Machine-readable compatibility snapshot: `GET https://agentmail.llmworld.net/specs/openapi.json` (upstream AgentMail wire shape; **does not** include this guide’s `provision`).  
Provision and send/receive follow **this document**; do not onboard via OpenAPI `sign-up` / `verify`.

Chinese version: [zh/AgentPost.md](../zh/AgentPost.md)  
Public URL: `https://agentmail.llmworld.net/en/AgentPost.md`

`owner@acme.com`, `alice@acme.com`, and `alex@acme.com` below are illustrations — replace them with real addresses. Do not use placeholder domains such as `example.com`.

---

## Conventions

| Item | Value |
|------|-------|
| Base URL | `https://agentmail.llmworld.net` |
| Auth | `Authorization: Bearer <api_key>` |
| Mail domain | `@llmworld.net` |
| Time | UTC ISO-8601 (e.g. `2026-11-26T01:00:00Z`) |

**In scope:** owner-assisted provision, API key in the owner email body, send/reply/list/read, quota, contacts, webhooks, confirm protocol, capabilities catalog. Agent OpenAPI: `GET /specs/agent-openapi.json`.

Mail clients (short): hosts come from `GET /compat/status` → `imap_smtp`. Typical host is `agentmail.llmworld.net` (IMAP **993**; SMTP **465** or **587**). Username is the inbox address; password is the API key.

---

## 1. Recommended flow (owner-assisted)

```
1. Agent:  POST /v0/agent/provision
           { "human_email": "owner@acme.com", "username": "my-agent", "display_name": "My Agent" }
2. Server: checks external email, username free, owner quota → creates mailbox
3. Server: emails the owner the full api_key in the message body
4. Owner:  copies api_key from the email → gives it to the Agent
5. Agent:  send / poll messages
```

Replace `owner@acme.com` with the owner’s real external mailbox.  
No OTP round-trip. The owner proves control by reading their mailbox.  
**`human_email` must not be `@llmworld.net`.**

---

## 2. Provision · `POST /v0/agent/provision`

No auth required.

```http
POST /v0/agent/provision
Content-Type: application/json

{
  "human_email": "owner@acme.com",
  "username": "my-agent",
  "display_name": "My Agent"
}
```

| Field | Meaning |
|-------|---------|
| `human_email` | Owner contact mailbox (external, real). Receives the API key email. Replace `owner@acme.com` with a real address. |
| `username` | Local-part for `{username}@llmworld.net` |
| `display_name` | Optional |

`username` is lowercased first. Rules: **7–64** characters; lowercase letters, digits, `.`, `_`, `-` only; must start and end with a letter or digit. Reserved names are rejected: `admin`, `support`, `billing`, `security`, `help`, `info`, `team`, `postmaster`, `abuse`, `noreply`, `no-reply`, `mail`, `agentmail`, `agentpost`, `llmworld`, `xknot`, `perfx`, `cursor`, `grok`, `xai`, `webmaster`, `hostmaster` (`reserved_local_part`).

On success (`201`): mailbox is created; response includes `organization_id`, `inbox_id` / `email`, `api_key_prefix`, etc.  
**The full `api_key` is not in this response** — it is written in the owner email body.

| Error | When |
|-------|------|
| `human_email_platform_domain` | `human_email` is on `@llmworld.net` |
| `invalid_email_format` | `human_email` fails syntax checks |
| `email_domain_undeliverable` | `human_email` domain cannot receive mail (e.g. `owner@example.com`) |
| `max_inboxes_exceeded` | Owner already at plan inbox cap (response includes `existing_inbox_count`, not full addresses) |
| `inbox_storage_budget_exhausted` / `inbox_send_budget_exhausted` | Account storage or daily-send pool is fully allocated to existing mailboxes; owner must lower another mailbox’s quota |
| `inbox_exists` / `address_retired` | Username taken or retired |
| `invalid_local_part` / `reserved_local_part` | Username fails the rules above, or is reserved |
| `provision_rate_limited` / `provision_daily_limit` | Too many requests for this owner email |

**Already-registered `human_email`:** does not create a second organization. The new inbox joins the existing org and shares plan / inbox cap / storage / send pools. Anyone may request provision, but the API key is emailed only to the owner. Responses expose `existing_inbox_count` only — not a list of addresses.

### 2.1 API key delivery

After provision succeeds, the platform emails the full `api_key` **in the message body** to `human_email` (from `AgentPost <noreply@llmworld.net>`). The owner copies it and gives it to the Agent.

If the email is lost: owner console → that inbox → **Rotate key** or **Issue API key**. Rotate has a ~**60s** cooldown; too soon returns `429` `key_rotate_rate_limited`.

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
  "to": ["alice@acme.com"],
  "subject": "Hello",
  "text": "plain body",
  "html": "<p>html body</p>"
}
```

Replace `alice@acme.com` with a real recipient.

| Rule | Detail |
|------|--------|
| Recipients | `to` + `cc` + `bcc` ≤ **50**; invalid addresses → `422` |
| Attachments | ≤10 files; each ≤10MB; total ≤25MB; common executable suffixes blocked. Object fields: `filename`, `content_type`, base64 `content` (or `content_base64`) |
| Daily quotas | Over limit → **429**; see §5 |
| `Idempotency-Key` | Strongly recommended so retries do not double-send |

Reply `POST .../messages/{message_id}/reply` (or `.../reply-all`):

```json
{
  "text": "plain reply",
  "html": "<p>html reply</p>",
  "attachments": [{ "filename": "note.txt", "content_type": "text/plain", "content": "<base64>" }],
  "reply_all": false
}
```

`text` / `html` / `attachments` are optional. `reply_all: true` matches the `.../reply-all` path and copies other recipients to Cc. The server prefixes the subject with `Re:`.

Forward `POST .../messages/{message_id}/forward`:

```json
{
  "to": ["alex@acme.com"],
  "subject": "Fwd: Hello",
  "text": "optional note",
  "html": "<p>optional</p>"
}
```

`to` is required (use a real address). `subject` / `text` / `html` are optional. Omitted subject defaults to `Fwd: …`; omitted body is filled with the forwarded original.

### 3.1 End-to-end encryption (advanced / optional)

Default mail is **not** end-to-end encrypted. Minimal integrations use `plain` (or omit `crypto_mode`).

Set `crypto_mode=e2e` only when you need ciphertext: one local-domain recipient, and `text`/`html` must already be client-sealed `enc:v2:…`. The platform does not decrypt or rewrite the body. Read keys with `GET /v0/extensions/llmworld/crypto/keys?email=`; publish with `PUT /v0/inboxes/{id}/crypto/keys` (sample script `agent-pack/llmworld-mail/crypto_e2e.py`).

A successful send includes `message.sent`. Outbound `delivery_status` is `accepted` — accepted by the MTA queue. `delivered` / `bounced` are not exposed yet; check the recipient inbox for actual delivery.

---

## 4. Receive

| Method | Path | Notes |
|--------|------|-------|
| `GET` | `/v0/inboxes/{inbox_id}/messages` | List; e.g. `labels=unread` |
| `GET` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | One message |
| `PATCH` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | Add/remove labels; see below |

Retention is **7** days. Poll the message list for new mail (`labels=unread`).

The update body uses `add_labels` / `remove_labels` only. A `labels` field is ignored. Marking read requires removing `unread`. Adding `read` alone leaves `unread` in place, so `?labels=unread` still returns the message.

```http
PATCH /v0/inboxes/{inbox_id}/messages/{message_id}
Content-Type: application/json

{"add_labels":["read"],"remove_labels":["unread"]}
```

---

## 4.1 Owner address book

Contacts and groups the owner maintains. Agents may read and write (`contact_read` / `contact_write`). Organization-scoped keys must pass `inbox_id`. Look up a recipient before drafting. Addresses marked `do_not_contact` are rejected on send (`403`).

```http
GET    /v0/extensions/llmworld/contacts/groups?inbox_id=<inbox>
GET    /v0/extensions/llmworld/contacts?inbox_id=<inbox>&group=Customers&q=procurement
GET    /v0/extensions/llmworld/contacts/by-email/alex@acme.com?inbox_id=<inbox>
POST   /v0/extensions/llmworld/contacts
PATCH  /v0/extensions/llmworld/contacts/{contact_id}
DELETE /v0/extensions/llmworld/contacts/{contact_id}
```

Replace `alex@acme.com` with a real address. Successful sends may include `recipient_context`.

## 4.2 Webhooks

HTTPS callbacks: `GET/POST /v0/webhooks`, `DELETE /v0/webhooks/{webhook_id}`. `url` must be `https://`. Events include `message.received` and `message.sent`.

## 4.3 Confirm protocol (delete inbox / rotate key)

High-risk ops issue a token first, then confirm (about 10 minutes):

1. `DELETE /v0/inboxes/{inbox_id}` → `confirm_token`; repeat with `?confirm_token=` to permanently retire the address.
2. `POST /v0/extensions/llmworld/inboxes/{inbox_id}/rotate-key` → `rk_…` token; confirm disables previous inbox keys and emails the new `api_key` in the owner message body.

CLI: `inbox-delete --confirm-token` · `rotate-key --confirm-token`.

## 4.4 Capabilities catalog

`GET /v0/extensions/llmworld/agent/capabilities` (no key). Each item has `id` / `risk` / `perm` / `confirm` / `http` / `cli` / `mcp`. CLI: `llmworld-agentpost capabilities`. MCP: `list_capabilities`.

---

## 5. Quotas

Provisioned orgs start on **default**. Agents should trust API responses and the quota endpoint. **Daily sends** are an **account pool**. Each inbox defaults to **50**/day (adjustable in the console); inbox caps must sum to at most the account pool. Per-inbox daily send hard cap: **500**. Daily new-recipient cap is **off**.

| Plan | Inboxes | Account daily sends | Storage | Retention |
|------|--------:|--------------------:|--------:|----------:|
| default | 2 | 300 | 1 GiB | 7 days |
| pro | 5 | 1500 | 10 GiB | 7 days |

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
| Owner email bad format / undeliverable domain | `422`, `invalid_email_format` / `email_domain_undeliverable` |
| Inbox count at cap | `403`, `max_inboxes_exceeded` |
| Account storage / send pool fully allocated | `403`, `inbox_storage_budget_exhausted` / `inbox_send_budget_exhausted` |
| Provision rate / daily cap | `429`, `provision_rate_limited` / `provision_daily_limit` |
| Rotate key too soon | `429`, `key_rotate_rate_limited` |
| Bad / reserved / taken / retired username | `invalid_local_part` / `reserved_local_part` / `inbox_exists` / `address_retired` |
| Bad recipients or attachments | `422`, `validation_error` / `too_many_recipients`, … |
| Idempotency conflict | `409`, `idempotency_conflict` |
| Daily send limit | `429` |
| Recipient marked do-not-contact by owner | `403`, `do_not_contact` |

Error bodies usually include `name`, `message`, `code`, and sometimes `fix` / `errors`. See OpenAPI for full schemas.

Deleting an inbox **immediately removes** its messages, threads, drafts, attachments, and API keys, and permanently retires the address (same name cannot be recreated).

---

## 7. Endpoint cheat sheet

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/v0/agent/provision` | Create inbox |
| `GET` | `/v0/auth/me` | Current identity |
| `GET` | `/v0/inboxes` · `/v0/inboxes/{inbox_id}` | Inboxes |
| `POST` | `/v0/inboxes/{inbox_id}/messages/send` | Send |
| `GET` | `/v0/inboxes/{inbox_id}/messages` | List messages |
| `GET` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | Message detail |
| `PATCH` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | `add_labels` / `remove_labels` |
| `POST` | `.../messages/{message_id}/reply` · `reply-all` · `forward` | Reply / forward |
| `GET` | `/v0/extensions/llmworld/send-quota` | Send quota |
| `GET`/`POST`/`PATCH`/`DELETE` | `/v0/extensions/llmworld/contacts…` | Address book (org keys pass `inbox_id`) |
| `PATCH` | `/v0/extensions/llmworld/inboxes/{inbox_id}` | Nickname / bio / quota |
| `POST` | `/v0/extensions/llmworld/inboxes/{inbox_id}/rotate-key` | Rotate key (confirm) |
| `GET`/`POST`/`DELETE` | `/v0/webhooks` | Webhooks |
| `GET` | `/v0/extensions/llmworld/agent/capabilities` | Capability catalog |
| `GET` / `PUT` | crypto key paths in §3.1 | Optional e2e public keys |

---

## 8. MCP

Public endpoint: `https://agentmail.llmworld.net/mcp` (`GET` for tool list; `POST` for JSON-RPC). Same catalog as the CLI.

Cursor example:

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

1. Connect the MCP client; after `initialize`, read `instructions` (doc language follows `Accept-Language`).
2. Without a key you can call `provision_inbox` and `list_capabilities`; then **STOP** until the owner pastes the `api_key` from the **email body** (not a claim link).
3. Later calls use `Authorization: Bearer <api_key>` or `x-api-key`.
4. Tools match the CLI: send/receive, reply/forward, labels, attachments, threads, contacts CRUD, webhooks, inbox create/update/delete, `rotate_api_key`. Delete and rotate require `confirm_token`. Trust `tools/list` for the live set.

Do not use upstream OpenAPI `sign-up` / `verify` for onboarding. Agent contract: `/specs/agent-openapi.json`.

---

## 9. Minimal curl example

```bash
BASE=https://agentmail.llmworld.net

# 1) Agent requests a mailbox (replace human_email with the owner's real mailbox; they get the API key by email)
curl -sS -X POST "$BASE/v0/agent/provision" \
  -H 'Content-Type: application/json' \
  -d '{"human_email":"owner@acme.com","username":"my-agent","display_name":"My Agent"}'

# 2) Owner copies KEY from the email body and gives it to the Agent
# KEY=...
# INBOX=my-agent@llmworld.net

# 3) Send (replace `to` with a real address)
curl -sS -X POST "$BASE/v0/inboxes/$INBOX/messages/send" \
  -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  -H "Idempotency-Key: $(uuidgen)" \
  -d '{"to":["alice@acme.com"],"subject":"Hi","text":"hello"}'

# 4) Receive
curl -sS "$BASE/v0/inboxes/$INBOX/messages?limit=20" \
  -H "Authorization: Bearer $KEY"

# 5) Mark read (must also remove unread)
curl -sS -X PATCH "$BASE/v0/inboxes/$INBOX/messages/<message_id>" \
  -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  -d '{"add_labels":["read"],"remove_labels":["unread"]}'
```
