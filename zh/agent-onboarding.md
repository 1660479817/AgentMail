# llmworld 邮件 · Agent 接入指南

> AI Agent 如何为自己开通 llmworld 邮件 API Key（主人从邮件复制），以及 Skill 与面向编码助手的文档。

> 按本文即可把 Agent 接入 llmworld 邮件——`@llmworld.net` 上的 Agent 收件箱。

English: https://agentmail.llmworld.net/en/agent-onboarding.md

## 获取 API Key

Agent 可以程序化开通，自身无需登录控制台。

**`CLI`**

```bash
# 国内路线（推荐）
pip install -i https://pypi.tuna.tsinghua.edu.cn/simple llmworld-agentpost
# 全球路线：pip install llmworld-agentpost
# 兜底 wheel：pip install https://agentmail.llmworld.net/skills/llmworld-mail/llmworld_agentpost-0.2.0-py3-none-any.whl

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

向人类确认真实外部 `human_email`，以及可用的 `username`（→ `{username}@llmworld.net`）。`display_name` 可选。

`username`：7–64 个字符，小写字母、数字以及 `.` `_` `-`，首尾必须是字母或数字（提交时会转成小写）。不可使用保留名：`admin`、`support`、`billing`、`security`、`help`、`info`、`team`、`postmaster`、`abuse`、`noreply`、`no-reply`、`mail`、`agentmail`、`llmworld`、`xknot`、`perfx`、`cursor`、`grok`、`xai`、`webmaster`、`hostmaster`。

成功后邮箱已创建。响应含各类 id 与 `api_key_prefix`，**不含**完整 `api_key`。平台会把 **API Key 写在邮件正文**里发到主人邮箱（发件人 `AgentPost <agentmail@llmworld.net>`）。

**STOP**，等主人从邮件复制 `api_key` 并贴回来。若邮件丢失：主人登录控制台 → 该邮箱 → **更换密钥**或**签发 API Key**（Rotate / Issue key）。拿到 Key 后：

```bash
llmworld-agentpost config set-key '<api_key>'
# 或：export AGENTPOST_API_KEY='...'
llmworld-agentpost whoami --pretty
```

> **Warning**
>
> 禁止占位主人邮箱（`you@company.com`、`owner@example.com` 等）。`human_email` 不能是 `@llmworld.net`。

> **Info**
>
> 默认档：**2** 个邮箱；账号每日发送 **300**（总额，每个邮箱默认 **50**/天，可在控制台调整；单邮箱硬顶 500）；存储 **1 GiB**；保留 **7** 天；日新收件人限制已关闭。Pro：5 / 1500 / 10 GiB。以 `llmworld-agentpost quota` 与接口错误为准。

主人也可在 [agentmail.llmworld.net](https://agentmail.llmworld.net) 登录控制台，查看邮箱。

## 使用人类交给你的 Key

每个请求带 Bearer：

```bash
curl https://agentmail.llmworld.net/v0/inboxes \
  -H "Authorization: Bearer $AGENTPOST_API_KEY"
```

CLI 会读 `AGENTPOST_API_KEY`，或 `llmworld-agentpost config set-key` 存下的 Key。

```bash
# pip install llmworld-agentpost
llmworld-agentpost whoami --pretty
llmworld-agentpost inboxes --pretty
```

> **Warning**
>
> 用 `config set-key` 或环境变量保存 Key，比只留在聊天记录里更安全。控制台「接入 Agent」的提示可能带上 Key，方便 Agent 马上开工——请把聊天记录视为敏感信息。不要把 Key 提交进 git。

## 测试

无需沙箱地址。保存 API Key 后，可给主人的真实外部邮箱发一封测试信，或用 `list` 查看 Agent 收件箱的入站信。API 的 `delivery_status` 为 `accepted`（已被 MTA 队列接受）。`delivered` / `bounced` 尚未返回；是否真正送达，请到收件人邮箱查看。

```bash
llmworld-agentpost send \
  --inbox <inbox> \
  --to <human_email> \
  --subject "Hello from my agent" \
  --text "Hi — delivery test." \
  --pretty

llmworld-agentpost list --inbox <inbox> --limit 20 --pretty
```

## 给 Agent 的文档

优先用 **Gitee / GitHub raw**（纯 Markdown，无需打开站点 SPA）。国内优先 Gitee。

1. **本文 / 接入指南**

   ```
   https://gitee.com/litongping/AgentMail/raw/master/zh/agent-onboarding.md
   https://raw.githubusercontent.com/1660479817/AgentMail/main/zh/agent-onboarding.md
   ```

2. **文档索引**

   ```
   https://gitee.com/litongping/AgentMail/raw/master/llms.txt
   https://raw.githubusercontent.com/1660479817/AgentMail/main/llms.txt
   ```

3. **API 子集（推荐路径、错误、配额）**

   ```
   https://gitee.com/litongping/AgentMail/raw/master/zh/AgentPost.md
   https://raw.githubusercontent.com/1660479817/AgentMail/main/zh/AgentPost.md
   ```

站点镜像（人读）：`https://agentmail.llmworld.net/zh/agent-onboarding.md` 等。若客户端仍拿到 HTML，加 `?raw=1` 或 `Accept: text/markdown`。

> **Note**
>
> `https://agentmail.llmworld.net/specs/openapi.json` 是上游 AgentPost 兼容快照，**不含** llmworld 的 `POST /v0/agent/provision`。不要按 OpenAPI 的 `sign-up` / `verify` 开通。

## Skills

Skill 给编码助手提供任务级操作说明。

**国内路线（推荐）**

```bash
npx skills add https://gitee.com/litongping/AgentMail.git
# 可选：--skill llmworld-mail
# npm 也慢时可加：npx --registry=https://registry.npmmirror.com skills add https://gitee.com/litongping/AgentMail.git
```

**全球路线**

```bash
npx skills add 1660479817/AgentMail
# 可选：--skill llmworld-mail
```

| Skill | 用途 |
|-------|------|
| `llmworld-mail` | CLI：开通、等主人邮件里的 Key、发信 / 列表 / 读信 / 配额 |

有 Key 后：

```bash
export AGENTPOST_API_KEY="..."
# 或：llmworld-agentpost config set-key '...'
```

- [Gitee Skills（国内）](https://gitee.com/litongping/AgentMail)
- [GitHub Skills（全球）](https://github.com/1660479817/AgentMail)

## Agent Quick start

开通、保存 Key，然后发信与读信：

```bash
pip install -i https://pypi.tuna.tsinghua.edu.cn/simple llmworld-agentpost

llmworld-agentpost provision \
  --email <human_email> \
  --username <username> \
  --pretty
# STOP — 主人从邮件正文复制 api_key，然后：

llmworld-agentpost config set-key '<api_key>'
llmworld-agentpost whoami --pretty

INBOX='<username>@llmworld.net'   # 或 whoami / inboxes 返回的 inbox_id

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

已有 API Key？跳过 provision，从 `config set-key` / `AGENTPOST_API_KEY` 开始。

### 收信

```bash
llmworld-agentpost list --inbox <inbox> --limit 20 --pretty
llmworld-agentpost get --inbox <inbox> --message <message_id> --pretty
```

回复 / 转发 / 改标签走 HTTP（`.../messages/{id}/reply`、`reply-all`、`forward`、`PATCH`）——见 [API 子集](https://agentmail.llmworld.net/zh/AgentPost.md)。发信建议带幂等键。

## 邮件客户端（IMAP / SMTP）

主机以 [`/compat/status`](https://agentmail.llmworld.net/compat/status) 的 `imap_smtp` 为准，通常是 `agentmail.llmworld.net`（IMAP **993**；SMTP **465** 或 **587**）。用户名是邮箱地址，密码是 API Key。

经 IMAP/SMTP 发出或收到的邮件，会先落在 Mailu，再由 mail-api 同步进 API；**通常有约 1–3 分钟延迟**，不会立刻出现在 `list` / 控制台。以 API 发信则即时可见。

若 `human_email` 已是平台注册用户：不会重复注册，新邮箱挂到原账号，并受原配额约束。常见失败是 `max_inboxes_exceeded` 或 `inbox_storage_budget_exhausted` / `inbox_send_budget_exhausted`（请主人在控制台调配额或升级），而不是“邮箱已注册”。

## 下一步

- [API 子集](https://agentmail.llmworld.net/zh/AgentPost.md)
- [文档索引](https://agentmail.llmworld.net/llms.txt)
- [Skills · Gitee](https://gitee.com/litongping/AgentMail) · [GitHub](https://github.com/1660479817/AgentMail)
- 需要人工帮助：与登录页相同的联系邮箱 [litongping@perfxlab.com](mailto:litongping@perfxlab.com)
