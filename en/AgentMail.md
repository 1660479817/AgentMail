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
Legacy OTP signup (`sign-up` → `human` → `verify` → `inboxes`) still exists on the API but is **not** the recommended path.

---

## 1. Recommended flow (owner-assisted)

```
1. Agent:  POST /v0/agent/provision
           { "human_email": "owner@company.com", "username": "my-agent", "display_name": "My Agent" }
2. Server: checks external email, username free, owner quota → creates mailbox
3. Server: emails the owner a one-time claim link + history of their Agent mailboxes
4. Owner:  opens /app/claim/{token} (from the email; or GET /v0/agent/claim/{token}) → copies api_key to the Agent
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

On success (`201`): mailbox is created; response includes `organization_id`, `inbox_id` / `email`, `api_key_prefix`, `claim_expires_at`, `existing_inboxes`.  
**The full `api_key` is not in this response** — only via the owner’s claim link.

| Error | When |
|-------|------|
| `human_email_platform_domain` | `human_email` is on `@llmworld.net` |
| `max_inboxes_exceeded` | Owner already at plan inbox cap |
| `inbox_exists` / `address_retired` | Username taken or retired |
| `invalid_local_part` / `reserved_local_part` | Bad username |
| `provision_rate_limited` / `provision_daily_limit` | Too many requests for this owner email |

### 2.1 Claim API key · UI / `GET /v0/agent/claim/{token}`

Opened from the owner email (one-time, ~24h). Human UI: `https://mail.llmworld.net/app/claim/{token}`; JSON: `GET /v0/agent/claim/{token}` (or `/v0/extensions/llmworld/owner/claim/{token}`). Returns `api_key` once; store it securely.

Owners can also sign in at `https://mail.llmworld.net/app/` (external email OTP) to manage mailboxes, quotas, webhooks, and reclaim keys.

```http
GET /v0/agent/claim/{token}
```

### 2.2 Who am I · `GET /v0/auth/me`

After the Agent has the key: confirms identity and quota (`max_inboxes`).

### 2.3 List inboxes

| Method | Path |
|--------|------|
| `GET` | `/v0/inboxes` |
| `GET` | `/v0/inboxes/{inbox_id}` |

---

## 3. Legacy OTP path (kept, not preferred)

`POST /v0/agent/sign-up` → `POST /v0/agent/human` → `POST /v0/agent/verify` → `POST /v0/inboxes`  
Still available for compatibility. Prefer §1 provision for new Agents.

---

## 4. Send

### 4.1 Send · `POST /v0/inboxes/{inbox_id}/messages/send`

```http
POST /v0/inboxes/{inbox_id}/messages/send
Authorization: Bearer <api_key>
Content-Type: application/json
Idempotency-Key: <unique string per logical send>

{
  "to": ["alice@example.com"],
  "subject": "Hello",
  "text": "plain body",
  "html": "<p>html body</p>"
}
```

| Rule | Detail |
|------|--------|
| Recipients | `to` + `cc` + `bcc` ≤ **50** total |
| Attachments | ≤10 files; each ≤10MB; total ≤25MB; common executable suffixes blocked |
| Daily quotas | Daily send count and daily new recipients (§6); over limit → **429** |
| `Idempotency-Key` | Strongly recommended so retries do not send duplicates |

Same key + same body → cached response. Same key + different body → **409** `idempotency_conflict`.

Reply / forward:

| Method | Path |
|--------|------|
| `POST` | `/v0/inboxes/{inbox_id}/messages/{message_id}/reply` |
| `POST` | `.../reply-all` |
| `POST` | `.../forward` |

---

## 5. Receive

### 5.1 Pull messages

| Method | Path | Notes |
|--------|------|-------|
| `GET` | `/v0/inboxes/{inbox_id}/messages` | List; e.g. `labels=unread` |
| `GET` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | One message |
| `PATCH` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | Update labels (e.g. mark read) |

Retention defaults to **7** days; older mail is not visible via the API.  
When storage is full, newer mail is kept preferentially.

Some inbound mail that fails sender authentication may have body/attachments stripped and will not fire the normal “new mail” notification; inspect security-related fields on the message.

### 5.2 Webhooks: push on new mail

**Purpose:** Avoid polling `GET .../messages`. Provide a public **HTTPS** URL; when a subscribed event occurs (e.g. new mail), the platform `POST`s once to that URL.

Best for always-on Agent backends. If the Agent runs intermittently with no fixed callback, use §5.1 polling only.

**Create subscription:**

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

Response includes `webhook_id` and `secret` (for signature verification; store securely).

**Callback shape:**

- URL must be `https://` (`http://` is rejected)
- If `event_types` is sent, it must be non-empty; omit the field to subscribe to all events
- Method: `POST`, `Content-Type: application/json`
- Header: `X-AgentMail-Signature` = hex HMAC-SHA256 of the **raw body** with `secret`
- Body fields include `type` / `event_type` (e.g. `message.received`), `created_at`, `event` (message object)

Verify the signature before handling; return 2xx quickly and do heavy work asynchronously.

**Delivery events (current production):** A successful API send reliably yields `message.sent` with outbound `delivery_status=accepted` (our MTA accepted the message for queueing). **`message.delivered` / `message.bounced` are not emitted automatically today** — the DSN → `/internal/delivery` path is not wired to Mailu/Postfix. Do not build business logic on final delivery states until that is connected.

**Manage:**

| Method | Path |
|--------|------|
| `GET` | `/v0/webhooks` |
| `GET` | `/v0/webhooks/{webhook_id}` |
| `PATCH` / `DELETE` | `/v0/webhooks/{webhook_id}` |

WebSocket events also exist (see OpenAPI / AsyncAPI); for a minimal integration prefer webhooks or polling.

---

## 6. Quotas

Provisioned orgs start on **free**. Owners can self-upgrade with **points** in the console; Agents should trust API responses and the quota endpoint.

**Points:** start at 0; first successful send each UTC day awards +1. Free→Pro costs 1; Pro→Business costs 7.

| Plan | Inboxes | Daily sends (account) | Daily new recipients (account) | Storage (account) | Retention |
|------|--------:|----------------------:|-------------------------------:|------------------:|----------:|
| free | 1 | 50 | 50 | 1 GiB | 7 days |
| pro | 3 | 100 | 100 | 5 GiB | 7 days |
| business | 10 | 500 | 200 | 20 GiB | 7 days |

Notes:

- **Daily sends / storage**: plan totals are account-level; allocate per mailbox in Owner Console (**sum ≤ account budget**). New mailboxes default to **50/day + 1 GiB** (capped by remaining budget).
- **Daily new recipients**: counted once per account (contacts are account-scoped), not split per mailbox.

Current send quota:

```http
GET /v0/extensions/llmworld/send-quota?inbox_id=<inbox_id>
Authorization: Bearer <api_key>
```

Over limit: HTTP **429**; use `code` / `message` to back off or prompt the user.

---

## 7. Common errors

| Situation | You may see |
|-----------|-------------|
| Human email on `@llmworld.net` | `422`, `human_email_platform_domain` |
| Inbox count at cap for that owner | `403`, `code=max_inboxes_exceeded` |
| Provision rate / daily cap | `429`, `provision_rate_limited` / `provision_daily_limit` |
| Claim used or expired | `410`, `claim_used` / `claim_expired` |
| Illegal or reserved username | `invalid_local_part` / `reserved_local_part` |
| Username taken / retired | `409`, `inbox_exists` / `address_retired` |
| Invalid recipient address | `422`, `validation_error` (with `errors[].path`) |
| Idempotency key reused with different body | `409`, `idempotency_conflict` |
| Daily send limit | `429` |
| Bad recipients or attachments | `validation_error`, `too_many_recipients`, … |
| Capability not implemented | `501`, `not_implemented` |
| Legacy OTP path: create before verify | `403`, `org_unverified` |

**Naming:** query param `limit` = page size; field `max_inboxes` = max mailboxes per account (do not confuse them).

**Where to read `max_inboxes`:**
- `GET /v0/organizations`
- `GET /v0/auth/me`
- `POST /v0/agent/provision` response context / plan settings  
Not on `GET /v0/inboxes` / `GET /v0/inboxes/{id}` items.

**Delete inbox:** First `DELETE /v0/inboxes/{id}` returns `confirm_token` (no delete yet). Call again with `?confirm_token=` → **204**; address is permanently `retired` (cannot be recreated).

**Pagination:** `page_token` is a cursor (timestamp+id); legacy numeric offsets still work for one migration period. Prefer webhooks + `message_id` dedupe for incremental sync.

**Delivery (today):** Only `message.sent` + `delivery_status=accepted` are guaranteed. Do not treat `delivered`/`bounced` as available.

**Same-domain receive:** `POST .../messages/send` to a platform inbox (including self-send) immediately writes an `unread` inbound projection and may emit `message.received`. IMAP dedupes on `external_message_id` while ignoring pure `sent` rows. First sync / UIDVALIDITY reset is backfill and **does not** fire webhooks.

**SMTP send (same rules as API):** Client/device SMTP (username = mailbox, password = API key) counts toward daily quota and points, and appears in the Owner Console send log. Over limit, SMTP AUTH / submit is rejected (same meaning as API `429`). Prefer `POST .../messages/send` when possible.

Error bodies usually include `name`, `message`, `code`, and sometimes `fix`.

---

## 8. Endpoint cheat sheet

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/v0/agent/provision` | Owner-assisted create inbox |
| `GET` | `/v0/agent/claim/{token}` | One-time API key reveal |
| `GET` | `/v0/auth/me` | Current identity |
| `GET` | `/v0/inboxes` | List inboxes |
| `GET` | `/v0/inboxes/{inbox_id}` | Inbox detail |
| `DELETE` | `/v0/inboxes/{inbox_id}` | Delete inbox (two-step confirm) |
| `POST` | `/v0/inboxes/{inbox_id}/messages/send` | Send |
| `GET` | `/v0/inboxes/{inbox_id}/messages` | List messages |
| `GET` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | Message detail |
| `PATCH` | `/v0/inboxes/{inbox_id}/messages/{message_id}` | Update labels |
| `POST` | `.../messages/{message_id}/reply` | Reply |
| `POST` | `/v0/webhooks` | Create webhook |
| `GET` | `/v0/webhooks` | List webhooks |
| `GET` | `/v0/extensions/llmworld/send-quota` | Send quota |
| `POST` | `/v0/agent/sign-up` | Legacy OTP signup |
| `POST` | `/v0/agent/human` | Legacy bind email + OTP |
| `POST` | `/v0/agent/verify` | Legacy submit OTP |
| `POST` | `/v0/inboxes` | Legacy create inbox (verified org) |

Optional: drafts, threads, IMAP/SMTP (username = full email, password = API key; IMAP `993`, SMTP `465`/`587`). **SMTP sends share quota / send log / points with API sends** and are rejected when over limit. See OpenAPI for details.

---

## 9. Minimal curl example

```bash
BASE=https://mail.llmworld.net

# 1) Agent requests a mailbox (owner gets claim email)
curl -sS -X POST "$BASE/v0/agent/provision" \
  -H 'Content-Type: application/json' \
  -d '{"human_email":"you@example.com","username":"my-agent","display_name":"My Agent"}'
# → inbox_id / email; api_key is NOT in this response

# 2) Owner opens the claim link from email, then gives KEY to the Agent
# curl -sS "$BASE/v0/agent/claim/<token-from-email>"
# KEY=...
# INBOX=my-agent@llmworld.net

# 3) Send
curl -sS -X POST "$BASE/v0/inboxes/$INBOX/messages/send" \
  -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  -H "Idempotency-Key: $(uuidgen)" \
  -d '{"to":["alice@example.com"],"subject":"Hi","text":"hello"}'

# 4) Receive
curl -sS "$BASE/v0/inboxes/$INBOX/messages?limit=20" \
  -H "Authorization: Bearer $KEY"
```
