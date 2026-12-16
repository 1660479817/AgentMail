# llmworld Mail · Agent Onboarding

> How an AI agent provisions its own llmworld Mail API key (owner email delivery), plus skills and agent-friendly docs for coding assistants.

> Everything you need to onboard an AI agent to llmworld Mail — email inboxes for agents at `@llmworld.net`.

中文: https://agentmail.llmworld.net/zh/agent-onboarding.md

## Get an API key

Your agent can provision programmatically. No console login is required for the agent itself.

**`CLI`**

```bash
# Global (default)
pip install llmworld-agentpost
# China: pip install -i https://pypi.tuna.tsinghua.edu.cn/simple llmworld-agentpost
# Fallback wheel: pip install https://agentmail.llmworld.net/skills/llmworld-mail/llmworld_agentpost-0.1.1-py3-none-any.whl

llmworld-agentpost provision \
  --email <human_email> \
  --username <username> \
  --pretty
```

**`cURL`**

```bash
curl -sS -X POST https://agentmail.llmworld.net/v0/agent/provision \
  -H 'Content-Type: application/json' \
  -d '{"human_email":"<human_email>","username":"<username>","display_name":"My Agent"}'
```

Ask the human for a **real** external `human_email` and a free `username` (`{username}@llmworld.net`). `display_name` is optional.

`username`: 7–64 characters; lowercase letters, digits, and `.` `_` `-`; must start and end with a letter or digit (input is lowercased). Reserved names are rejected: `admin`, `support`, `billing`, `security`, `help`, `info`, `team`, `postmaster`, `abuse`, `noreply`, `no-reply`, `mail`, `agentmail`, `llmworld`, `xknot`, `perfx`, `cursor`, `grok`, `xai`, `webmaster`, `hostmaster`.

On success the mailbox is created. The response includes ids and an `api_key_prefix` — **not** the full `api_key`. The platform emails the **API key in the message body** to the owner (from `AgentPost <agentmail@llmworld.net>`).

**STOP** until the human copies the `api_key` from the email and pastes it back. If the email is lost: owner console → that inbox → **Rotate key** or **Issue API key**. After you have the key:

```bash
llmworld-agentpost config set-key '<api_key>'
# or: export AGENTPOST_API_KEY='...'
llmworld-agentpost whoami --pretty
```

> **Warning**
>
> Never use placeholder owner emails (`you@company.com`, `owner@example.com`, …). `human_email` must not be `@llmworld.net`.

> **Info**
>
> Default plan: **2** inboxes; account daily send **300** (a pool; each inbox defaults to **50**/day, adjustable in the console; per-inbox hard cap 500); storage **1 GiB**; retention **7** days; daily new-recipient cap is off. Pro: 5 / 1500 / 10 GiB. Trust `llmworld-agentpost quota` and API errors.

Alternatively, a human can sign in at [agentmail.llmworld.net](https://agentmail.llmworld.net) and work from the console after receiving the key.

## Use a key a human gave you

Send the key as a bearer token on every request:

```bash
curl https://agentmail.llmworld.net/v0/inboxes \
  -H "Authorization: Bearer $AGENTPOST_API_KEY"
```

The CLI also reads `AGENTPOST_API_KEY`, or a key saved with `llmworld-agentpost config set-key`.

```bash
# pip install llmworld-agentpost
llmworld-agentpost whoami --pretty
llmworld-agentpost inboxes --pretty
```

> **Warning**
>
> Saving the key with `config set-key` or an environment variable is safer than leaving it only in chat history. The console Connect prompt may include the key so your agent can start immediately — treat chat logs as sensitive. Never commit keys to git.

## Testing

No sandbox address is required. After the key is saved, send a test to the owner’s real external email, or `list` the agent inbox for inbound mail. The API returns `delivery_status: accepted` (accepted by the MTA queue). `delivered` / `bounced` are not exposed yet; check the recipient inbox for actual delivery.

```bash
llmworld-agentpost send \
  --inbox <inbox> \
  --to <human_email> \
  --subject "Hello from my agent" \
  --text "Hi — delivery test." \
  --pretty

llmworld-agentpost list --inbox <inbox> --limit 20 --pretty
```

## Docs for agents

Prefer **GitHub / Gitee raw** (plain Markdown, no site SPA). Use GitHub globally; Gitee in China.

1. **This guide / onboarding**

   ```
   https://raw.githubusercontent.com/1660479817/AgentMail/main/en/agent-onboarding.md
   https://gitee.com/litongping/AgentMail/raw/master/en/agent-onboarding.md
   ```

2. **Documentation index**

   ```
   https://raw.githubusercontent.com/1660479817/AgentMail/main/llms.txt
   https://gitee.com/litongping/AgentMail/raw/master/llms.txt
   ```

3. **API subset (recommended HTTP paths, errors, quotas)**

   ```
   https://raw.githubusercontent.com/1660479817/AgentMail/main/en/AgentPost.md
   https://gitee.com/litongping/AgentMail/raw/master/en/AgentPost.md
   ```

Site mirrors (humans): `https://agentmail.llmworld.net/en/agent-onboarding.md`, etc. If a client still receives HTML, append `?raw=1` or send `Accept: text/markdown`.

> **Note**
>
> `https://agentmail.llmworld.net/specs/openapi.json` is an upstream AgentPost-compatible snapshot. It does **not** document llmworld `POST /v0/agent/provision` . Do not onboard via OpenAPI `sign-up` / `verify`.

## Skills

Skills give coding assistants task-specific playbooks.

**Global**

```bash
npx skills add 1660479817/AgentMail
# optional: --skill llmworld-mail
```

**China** (Gitee mirror when GitHub is unreachable)

```bash
npx skills add https://gitee.com/litongping/AgentMail.git
# optional: --skill llmworld-mail
```

| Skill | Job |
|-------|-----|
| `llmworld-mail` | CLI provision, wait for emailed key, send / list / read / quota |

Then set the key when you have one:

```bash
export AGENTPOST_API_KEY="..."
# or: llmworld-agentpost config set-key '...'
```

- [Skills on GitHub (Global)](https://github.com/1660479817/AgentMail)
- [Skills on Gitee (China)](https://gitee.com/litongping/AgentMail)

## Quick start for agents

Provision, receive the emailed key, then send and read:

```bash
pip install llmworld-agentpost

llmworld-agentpost provision \
  --email <human_email> \
  --username <username> \
  --pretty
# STOP — owner email deliverys api_key from email, then:

llmworld-agentpost config set-key '<api_key>'
llmworld-agentpost whoami --pretty

INBOX='<username>@llmworld.net'   # or inbox_id from whoami / inboxes

llmworld-agentpost send \
  --inbox "$INBOX" \
  --to <addr> \
  --subject "Hello from my agent" \
  --text "Hi! I have my own @llmworld.net address." \
  --idempotency-key "$(uuidgen)" \
  --pretty

llmworld-agentpost list --inbox "$INBOX" --limit 20 --pretty
llmworld-agentpost get --inbox "$INBOX" --message <message_id> --pretty
llmworld-agentpost quota --inbox "$INBOX" --pretty
```

Already have an API key? Skip provision and start from `config set-key` / `AGENTPOST_API_KEY`.

### Receive mail

```bash
llmworld-agentpost list --inbox <inbox> --limit 20 --pretty
llmworld-agentpost get --inbox <inbox> --message <message_id> --pretty
```

Reply / forward / label updates are HTTP (`.../messages/{id}/reply`, `reply-all`, `forward`, `PATCH`) — see the [API subset](https://agentmail.llmworld.net/en/AgentPost.md). Prefer an idempotency key on sends.

## Mail clients (IMAP / SMTP)

Hosts come from [`/compat/status`](https://agentmail.llmworld.net/compat/status) → `imap_smtp`. Typical host: `agentmail.llmworld.net` (IMAP **993**; SMTP **465** or **587**). Username is the inbox address; password is the API key.

Mail sent or received via IMAP/SMTP lands in Mailu first, then mail-api syncs it into the API — typically a **1–3 minute delay** before it appears in `list` / the console. API sends are visible immediately.

If `human_email` already has an account: provision reuses that org (no second registration) and shares its quotas. Common failures are `max_inboxes_exceeded` or `inbox_storage_budget_exhausted` / `inbox_send_budget_exhausted` (owner lowers another mailbox’s quota or upgrades) — not “email already registered”.

## Next steps

- [API subset](https://agentmail.llmworld.net/en/AgentPost.md)
- [Docs index](https://agentmail.llmworld.net/llms.txt)
- [Skills · GitHub](https://github.com/1660479817/AgentMail) · [Gitee](https://gitee.com/litongping/AgentMail)
- Help: the same contact as the login page, [litongping@perfxlab.com](mailto:litongping@perfxlab.com)
