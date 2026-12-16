# llmworld 邮件 · 对外文案审校（首页 + 登录页）

> 复核对象：`https://agentmail.llmworld.net/`、`https://agentmail.llmworld.net/login`
> 复核时间：2026-11-30 17:45（Asia/Shanghai）
> 线上版本：`index-1bfu8220.js`（2026-11-30 17:42 构建，与当前 `owner-console/src` 一致）
> 涉及源码：`owner-console/src/pages/MarketingHome.tsx`、`pages/Login.tsx`、`marketing/i18n.ts`、`marketing/UseCaseDemo.tsx`、`components/AgentConnectModal.tsx`、`owner-console/index.html`、`mail-api/services/system_mail_templates.py`
> 范围：原为审校建议。**§1 P0-1 / P0-2 已于 2026-11-30 落地并部署**；其余章节仍为待排建议。不涉及 `/claim`、控制台内部页面、`zh|en/AgentPost.md` 文档正文。

---

## 0. 一句话结论

页面骨架和信息层级没有问题（Hero → 信任 → 场景 → 能力 → 步骤 → 代码 → 隐私 → 联系）。要动的是两类：

1. **中英文不同步**：~~默认英文，但英文用户点主 CTA 会看到全中文弹窗；登录页会把后端的英文开发者报错直接摊给客户~~（**P0 已修**）；
2. **缺客户最想问的三件事**：多少钱/多少额度、数据怎么存/留多久、出问题找谁。

~~本次先改 §1 的 2 条~~ → 已完成；其余按 §9 的顺序排。

---

## 1. P0：先改这 2 条（✅ 已修）

### P0-1 英文用户点主 CTA，弹出全中文弹窗；提示词本身走不通 ✅

**现状**（`AgentConnectModal.tsx` 全文硬编码中文，不随语言切换）

- 标题 `Agent 一键接入`、说明 `把提示词发给 Agent，按引导完成注册与配置。`
- 步骤 `复制下方提示词` / `粘贴到 Agent 对话窗口，按引导完成` / `回到本控制台刷新，查看邮箱状态`
- 按钮 `复制提示词`
- 提示词（`agentConnectPrompt()`）：`Please read https://agentmail.llmworld.net/en/AgentPost.md and follow the steps to install and configure Agent Mail for me.`

四个问题叠在一起：

1. 默认语言是英文，主 CTA 落地却是中文；
2. 提示词**没带 owner 邮箱**，而 `provision` 必填 `human_email`，Agent 只能反问用户，流程断在第一步（控制台里调用时会传 `ownerEmail`，营销页没有）；
3. `install and configure Agent Mail` 有歧义：AgentPost 是**竞品**的名字，措辞又像要"安装"某个软件，实际是用 API 开邮箱；
4. 第 3 步"回到本控制台"只对控制台场景成立，营销页没有"本控制台"。

**建议**（文案 + 一个小交互）

- 弹窗按 `lang` 出中英文；标题 EN `Connect your agent` / ZH `接入 Agent`（去掉"一键"，实际是 4 步）；
- 增加一个"你的邮箱"输入框（用于接收领取邮件），提示词用输入值生成；
- 步骤改 4 步：复制指令 → 粘给 Agent → 打开我们发到你邮箱的领取链接 → 回来登录查看邮箱；
- 提示词重写：
  - EN `Set up an email inbox for me on llmworld. Follow https://agentmail.llmworld.net/en/AgentPost.md exactly. Use <you@company.com> as the owner email. When the claim email arrives, stop and tell me — I'll claim the API key and hand it back to you.`
  - ZH `帮我在 llmworld 开通一个邮箱，严格按 https://agentmail.llmworld.net/zh/AgentPost.md 的步骤执行；开通时使用我的邮箱 <you@company.com>。收到领取邮件后先停下来告诉我，我去领取 API Key 再交给你。`
- 按钮 EN `Copy prompt` / ZH `复制指令`；文档链接 `中文 · English` 保留。

---

### P0-2 登录页把后端开发者报错直接摊给客户 ✅

**现状（已修前）**：`Login.tsx` 多处 `payload?.message || '...'`，后端 `mail-api` 的 message 本身中英混写、且是开发者语言，前端原样展示在这一行 13px `truncate` 里。

| 触发 | 客户实际看到 |
|---|---|
| 请求过快 | `wait 42s before requesting another login code` |
| 当天次数用尽 | `max 10 login OTP emails per day for this address` |
| 邮箱格式错误 | `邮箱格式不正确`（英文界面也出现） |
| 域名不可达 | `该邮箱域名无法接收邮件，请检查是否拼写错误` |
| 用了 @llmworld.net | `请使用外部邮箱登录，不能使用 @llmworld.net` |
| 验证码错误/过期/未请求 | `invalid login code` / `login code expired; request a new one` / `no login code issued; request one first` |
| 尝试次数过多 | `too many OTP attempts; request a new code after cooldown` |

对外登录页出现 `otp`、`cooldown`、`request one first` 这类词，客户会以为走错了系统；长句还会被 `truncate` 切掉半句。

**建议**

- 前端不直接渲染 `payload.message`，按 `code` 映射本地化文案（对照表见 §3-1）；
- 后端 message 只作为日志与调试用，统一英文；
- 错误行改成可换行（去掉 `truncate`，或 `line-clamp-2` 并留两行高度）——中文比英文长，现在的宽度放不下。

---

## 2. 术语与品牌：先定一套

| 概念   | 现在页面上的写法                                        | 建议                                | 原因                                                                        |
| ---- | ----------------------------------------------- | --------------------------------- | ------------------------------------------------------------------------- |
| 产品名  | llmworld / llmworld 邮件 / AgentPost / Agent Mail | **llmworld Mail**（中文：llmworld 邮箱） | 文档标题是 "llmworld Mail"，首页只出现 llmworld；`AgentPost` 是竞品名（兼容层对标 agentmail.to） |
| 控制台  | 主人控制台 / 控制台 / owner console                     | **控制台**（EN `console`）             | "主人"是内部 API 语言（owner），对客户像宠物/客服话术                                         |
| 使用者  | 主人 / 人类 / 你 / 您                                 | **您**                             | 全站只有登录页一处"您"                                                              |
| 邮箱单位 | 邮箱 / 收件箱 / inbox                                | **邮箱**（地址）；**收件箱**只指"收到的信"        | 登录页说"不要使用 @llmworld.net 收件箱"，客户会以为和"邮箱"不是一回事                              |
| 凭证   | API Key / API 密钥 / 密钥                           | 首次 **API Key（密钥）**，之后 **密钥**      | 能力区用"密钥"、步骤区用"API Key"                                                    |
| 验证方式 | OTP / 验证码 / 邮箱验证码                               | **邮箱验证码**                         | `OTP` 是内部叫法                                                               |

英文侧同步：`inbox` 与 `mailbox` 不要混用；`owner console` → `console`；`OTP` → `email code`；`human` 不要用在面向客户的句子里。

---

## 3. 登录页（/login）

### 3-1 错误文案：按 code 映射

| API code | 现在的兜底 | 建议 EN | 建议 ZH |
|---|---|---|---|
| 429 `owner_otp_rate_limited` | 透出 `wait 12s before…` | `Please wait 12s before requesting another code.` | `请等待 12 秒后再获取验证码。` |
| 429 `owner_otp_daily_limit` | 透出英文 | `This address has reached today's code limit. Try again tomorrow.` | `这个邮箱今天的验证码次数已用完，请明天再试。` |
| `invalid_email_format` | `Invalid email` | `That email address doesn't look right.` | `邮箱格式不正确，请检查一下。` |
| `email_domain_undeliverable` | `Undeliverable domain` | `We can't deliver email to that domain. Check the spelling.` | `这个域名收不到邮件，请检查拼写。` |
| `human_email_platform_domain` | `Use an external email` | `Use your own email — @llmworld.net mailboxes can't sign in here.` | `请用你自己的邮箱登录，@llmworld.net 邮箱不能用在这里。` |
| `otp_missing` | 透出英文 | `Request a code first.` | `请先获取验证码。` |
| `otp_invalid` | 透出英文 | `That code isn't right. Check the email, or send a new code.` | `验证码不正确，请核对邮件或重新获取。` |
| `otp_expired` | 透出英文 | `That code has expired. Send a new one.` | `验证码已过期，请重新获取。` |
| `otp_attempts_exceeded` | 透出英文 | `Too many attempts. Request a new code.` | `尝试次数过多，请重新获取验证码。` |
| `otp_send_failed` | 透出英文 | `We couldn't send the code email. Try again in a minute.` | `验证码邮件没有发出去，请稍后再试。` |
| 其它 / 5xx | `Verification failed` | `Something went wrong on our side. Try again.` | `服务出了点问题，请重试。` |

429 分支现在先取 `payload.message`，会把英文透出来；改成只用 `retry_after_seconds` 拼本地化句子。

### 3-2 页面文案逐条

| 位置 | 现在 | 问题 | 建议 |
|---|---|---|---|
| `t.login.desc` EN | `Enter your personal email for a verification code — not an @llmworld.net inbox.` | `personal` 与错误提示里的 `external` 是同一件事的两种说法；先讲"不能用什么"太劝退 | `Use your own email address — not an @llmworld.net mailbox — and we'll send you a 6-digit code. First time? Signing in creates your account.` |
| `t.login.desc` ZH | `请输入您的个人邮箱获取验证码，不要使用 @llmworld.net 收件箱。` | "您"突兀；"收件箱"与"邮箱"混用 | `用你自己的邮箱接收 6 位验证码（不能是 @llmworld.net 邮箱）。首次登录会自动创建账户。` |
| 邮箱标签 | `Email` / `邮箱` | 和说明里的"个人/外部"对不上 | EN `Your email` / ZH `你的邮箱` |
| 验证码标签 | `Verification code` / `验证码` | 没说几位 | EN `6-digit code` / ZH `6 位验证码` |
| 获取按钮 | `Get code` / `获取验证码` | "Get"像是让用户自己找 | EN `Send code` / ZH `发送验证码` |
| 发送中 | `Sending` / `发送中` | 缺省略号，和 `Signing in…` 不一致 | `Sending…` / `发送中…` |
| 重发 | `Resend` / `重新发送` | 没说重发什么 | `Resend code` / `重新发送` |
| 冷却倒计时 | 按钮只显示 `42s` | 没有上下文，像冻结 | EN `Resend in 42s` / ZH `42 秒后可重发`（按钮宽度 `7.25rem` 需相应放宽） |
| 主按钮 | `Sign in / Sign up` / `登录/注册` | 斜杠像让用户二选一，而这是同一个动作 | EN `Continue` / ZH `继续`，账号是否新建交给 desc 解释 |
| `t.login.invalidEmail` | `Enter a valid external email` / `请输入有效的外部邮箱` | "外部邮箱"是内部术语 | EN `Enter a valid email address (not @llmworld.net)` / ZH `请输入有效的邮箱地址（不能是 @llmworld.net）` |
| `t.login.invalidOtp` | `Enter the 6-digit code` / `请输入 6 位验证码` | 没说在邮件里 | EN `Enter the 6-digit code from the email` / ZH `请输入邮件中的 6 位验证码` |
| `t.login.codeSent` | `Code sent — check your email` / `验证码已发送，请查收邮箱` | 没有有效期、没有"没收到怎么办"；实际 10 分钟有效（`OTP_TTL_MINUTES = 10`） | EN `Code sent. It expires in 10 minutes — check spam if it doesn't arrive.` / ZH `验证码已发送，10 分钟内有效；没收到请查看垃圾邮件。` |

### 3-3 结构性缺失

- **没有语言切换**：登录页读了 `useMarketingLang()`，但页面上没有任何切换控件，而 `localStorage` 默认 `en`。中文用户直接打开 `/login`、或换了设备，只会看到英文，也没有入口回中文。建议页头补 `EN | 中文`，与首页一致。
- **没有解释"登录之后能做什么"**：整页只有一句 desc。建议按钮下方补一行：
  - EN `We'll email a 6-digit code to this address. After signing in you can manage inboxes, keys, and contacts.`
  - ZH `验证码会发到上面的邮箱；登录后可以管理邮箱、密钥和联系人。`
- **提交按钮 disabled 无解释**：填了邮箱但没取验证码时，主按钮是灰的，页面上没有任何提示"先获取验证码"。要么在按钮旁加提示，要么允许点击后弹出 `请先获取验证码`。

---

## 4. 首页（/）逐条

### 4-1 英文语法/语义硬伤

| 位置 | 现在 | 问题 | 建议 |
|---|---|---|---|
| `t.features.items[4].body` | `OTP sign-in for humans to manage inboxes and access anytime.` | 句子不成立（manage…and access 不并列）；`OTP`/`humans` 是内部词 | `Sign in with an email code — no password — and manage inboxes, keys, and contacts anytime.` |
| `t.features.title` | `Everything agents need to run on email` | `run on email` 意为"以邮件为运行环境" | `Everything an agent needs to work over email` |
| `t.useCases.items[1].body` | `…your whole agent fleet, mailing together.` | 语义不成立，且像在描述群发 | `…many agents, one outbox each, no shared mailbox.` |
| `t.useCases.items[0].body` | `Your agent writes people like a teammate would — confirm plans, follow up, and hand off work…` | 主语是 "writes"，后半句变祈使句 | `…the way a teammate would — confirming plans, following up, and handing off work in the same thread.` |
| `t.how.steps[1].body` | `You open the claim link in your inbox and grant the agent its API key.` | 不是"授权"，是领取后转交 | `Open the one-time link we email you, then hand the API key to your agent.` |
| `t.how.steps[0].body` | `…opens an inbox tied to your email.` | 实际是"申请/创建"，且要等你确认 | `…requests an inbox linked to your email.` |
| `t.contact.body` | `For teams, platforms, and builders shipping agents — partnership terms that hold up in production.` | 没说清提供什么、下一步做什么 | `Running many agents, or embedding mailboxes in your product? Tell us your volume and timeline — we'll come back with a plan.` |

### 4-2 章节标题

| 位置 | 现在 ZH | 问题 | 建议 ZH |
|---|---|---|---|
| `t.hero.title` | 面向 AI Agent 的邮箱 | "面向"偏招标语感，与副标"给 AI 的邮箱"不呼应 | 给 AI Agent 的邮箱 |
| `t.hero.promptToggle` | 给 Agent 的说明 | "说明"像文档，这里是可执行指令 | 给 Agent 的指令 |
| `t.hero.openGuide` | 打开接入引导 | 点开的是同一个接入弹窗，不是引导页 | 查看接入步骤 |
| `t.why.title` | 独立需要边界 | 名词堆叠，看不出与下面三条的关系 | 有自己的身份，也有清晰的边界 |
| `t.why.eyebrow` | 隐私与边界 | 与 EN `Privacy & control` 不对应（control ≠ 边界） | 隐私与控制权 |
| `t.useCases.title` | 有邮箱的 Agent，才能对接整个世界 | "对接"是 B2B 黑话，"整个世界"空 | 有了自己的邮箱，Agent 能做什么 |
| `t.useCases.items[1].title` | 批量对外发信 | "批量"+"宣传"会被读成群发营销，正是客户最担心的 | 规模化通知 |
| `t.useCases.items[2].title` | 自己注册、自己办事 | "办事"口语 | 自主注册与操作 |
| `t.how.title` | 四步拿到生产级邮箱 | "拿到"口语；"生产级"是开发词 | 从申请到发出第一封信，只要四步 |
| `t.features.title` | Agent 跑在邮件上所需的一切 | "跑在…上"是内部口语 | Agent 用邮件工作需要的一切 |
| `t.features.items[4].title` | 主人控制台 | 见 §2 | 控制台 |
| `t.contact.title` | 准备给团队的 Agent 接上生产级邮箱了吗？ | "接上"口语；B 端反问句偏轻 | 给团队的 Agent 接上生产级邮箱 |

英文标题同步：

- `t.why.title` `Independence needs boundaries` → `Its own identity. Clear boundaries.`
- `t.useCases.title` → `What an agent can do with its own inbox`
- `t.how.title` → `From request to first email in four steps`
- `t.contact.title` → `Give your agents production email`
- `t.why.eyebrow` 保留 `Privacy & control`

### 4-3 中文正文语义

| 位置 | 现在 ZH | 问题 | 建议 ZH |
|---|---|---|---|
| `t.why.items[0].body` | 每个 Agent 都有可验证的 @llmworld.net——注册服务、收确认信、独立办事… | "可验证"缺宾语，且是可验证的"地址" | 每个 Agent 都有独立的 @llmworld.net 地址：用它注册服务、接收确认邮件，不必再借用你的个人邮箱。 |
| `t.useCases.items[0].body` | …确认安排、催进度、交接工作… | "催进度"略冒犯 | …确认安排、跟进进展、交接工作，都在同一封邮件里。 |
| `t.useCases.items[1].body` | 宣传、通知、提醒催办——每个 Agent 都有自己的发件箱，一群 Agent 一起对外发信。 | "宣传"暗示垃圾邮件；"催办"口语；"一群"像散兵 | 公告、通知和提醒，每个 Agent 用自己的发件箱发出——Agent 再多，也不共用一个邮箱。 |
| `t.how.steps[0].body` | Agent 按说明申请邮箱，并绑定你的常用邮箱。 | "绑定"不准确（只是填 human_email） | Agent 按接入指南申请邮箱，并填上你的常用邮箱。 |
| `t.how.steps[1].body` | 你打开邮件里的领取链接，把 API Key 交给 Agent。 | 没说一次性、没说 24 小时有效 | 打开我们发来的一次性领取链接，把 API Key 交给 Agent（24 小时内有效）。 |
| `t.how.steps[3].body` | 你随时登录主人控制台，统一管理邮箱、密钥和联系人。 | "主人控制台" | 随时登录控制台，统一管理邮箱、密钥和联系人。 |
| `t.features.items[1].body` | 发信、列表、读信——Agent 能持续推进对话。 | "列表"是接口动词 | 发信、读信、回复，支持线程与附件——对话不会中断。 |
| `t.features.items[2].body` | 新邮件到达即推送给 Agent，不必轮询收件箱。 | 尚可 | 新邮件一到达就推送给 Agent，不必反复轮询。 |
| `t.features.items[4].body` | 人类用 OTP 登录，随时管理邮箱与权限。 | "人类""OTP""权限"三处内部词 | 邮箱验证码登录，无需记密码；随时管理邮箱、密钥与联系人。 |
| `t.code.subtitle` | 复制示例，改一改就能用起来。 | 口语，且没说改哪里 | 复制请求，换成你的邮箱，直接运行。 |
| `t.contact.body` | 面向企业、平台与 Agent 服务商，提供可靠的合作方案。 | "合作方案"空，没有下一步 | 如果你要管理大量 Agent，或把邮箱能力接进自己的产品，欢迎聊聊容量、域名与对接方案。 |

### 4-4 按钮、标签、页脚

- 功能详情里的链接文案用的是 `t.code.eyebrow`（`Get started`），点进去是代码区。链接要说明去哪：EN `See the API` / ZH `查看 API 示例`。
- `t.code.tabProvision` `Open inbox` 与实际动作不符 → EN `Create inbox` / ZH `开通邮箱`（保留）。
- 页脚登录链接：已登录时仍显示 `Sign in` / `登录`，但指向 `/home`。已登录应显示 `Console` / `控制台`（`t.nav.console`）。
- 首屏三个 CTA（Connect / How it works / Sign in）与顶栏 Sign in 重复。建议首屏去掉文字链 `Sign in`，把主次留给"Connect your agent"。
- 页脚缺**服务条款 / 隐私政策 / 状态页**。邮件类产品没有这些链接，客户安全评审会直接问。建议补：EN `Terms · Privacy · Status` / ZH `服务条款 · 隐私政策 · 状态`。
- 页脚版权 `© 2026 llmworld · All rights reserved.` 没问题，保留。

### 4-5 语言与标点

- 全站中文用"你"，只有登录页用"您"——统一为"你"。
- 中文标点统一：`登录/注册` → `登录 / 注册`（若采纳新方案则直接用「继续」）；`10 分钟`、`24 小时`、`6 位` 前后加空格。
- 英文 `Not AI for your email — email for your AI.` 很好，保留；中文副标也保留——这是全页最好的一句。
- `AgentPost` 只出现在"兼容 agentmail.to API"这类说明里，面向客户的正文不要出现。

---

## 5. 建议补的内容（不是改错，是缺）

### 5-1 额度/价格条

首页完全没有"多少钱/多少额度"，开发者会默认这是纯销售制，直接关页。建议在 Features 与 How it works 之间加一行 3 格（数字以 `mail-api/services/plans.py` 为准）：

| EN | ZH |
|---|---|
| `Free to start · 50 sends/day` | `免费起步 · 每天 50 封` |
| `7-day retention on every plan` | `所有档位保留 7 天` |
| `Upgrade when you need more` | `需要更多再升级` |

### 5-2 与"标准邮件"的兼容性（现在完全没提）

README 写明人类客户端可以用 IMAP/SMTP（用户名=邮箱，密码=API Key）。这是很强的差异点——"Agent 的邮箱，人也能用任意客户端打开"。建议加进 Features：

- EN `Standard IMAP/SMTP` / `Your agent's mailbox opens in any mail client — it isn't a closed proprietary inbox.`
- ZH `标准 IMAP/SMTP` / `Agent 的邮箱在任何邮件客户端里都能打开，不是封闭的私有收件箱。`

### 5-3 数据与保留（信任）

隐私区只讲了加密，没讲最常被问的三件事：存在哪、留多久、能不能删。建议补一小段（FAQ 或详情抽屉），措辞与 `OPS.md`/`DATABASE.md` 对齐后再上：

- 全档保留 7 天，到期自动清理；
- 正文/附件落盘加密，密钥由平台托管（默认模式）；
- 支持按邮箱删除、退出。

### 5-4 FAQ 三条（省掉一半售前邮件）

放在 Contact 之前，折叠形式：

1. `Do I need my own domain?` / `需要自己有域名吗？` → 不需要，默认 `@llmworld.net`。
2. `Can my agent email Gmail or Outlook users?` / `能发给 Gmail、Outlook 用户吗？` → 能，走标准 SMTP；注意发信配额与退信策略。
3. `What if my agent's key leaks?` / `Agent 的密钥泄露了怎么办？` → 控制台可吊销 Key、停用邮箱。

---

## 6. 标题、描述与社交预览

**现状**（`owner-console/index.html`）

- `<title>llmworld</title>`，中英文都一样；没有 description、没有 OG/Twitter 卡片；
- `<html lang="zh-CN">` 写死，但默认语言是英文；
- favicon 不可用：`favicon.png` / `favicon.ico` 都是 83 字节的 32×32 PNG（像素值全 0，实测全透明），`favicon.svg` 是 90 字节的空占位，`index.html` 注释里也写了"暂无品牌 logo"。客户在标签页、书签、分享卡片里看到的都是空白。

**建议**

- `title`：EN `llmworld — Email inboxes for AI agents`；ZH `llmworld — 给 AI Agent 的邮箱`。在 `useMarketingLang` 里同步 `document.title` 和 `document.documentElement.lang`。
- `description`：
  - EN `Give every AI agent its own @llmworld.net inbox: create by API, send and receive real email. Sign in with an email code.`
  - ZH `为每个 AI Agent 开通 @llmworld.net 邮箱：API 创建、真实收发；邮箱验证码登录。`
- 补 `og:title` / `og:description` / `og:image`（1200×630，深色 Hero + 主标题）、`twitter:card=summary_large_image`、`canonical`。
- 按 `LOGO-BRIEF.md` 出至少 32/180/512 三档 favicon，别让客户在浏览器标签里看到空白。

---

## 7. 与文案相关的可读性

- **对比度**：`text-white/25`（页脚版权）、`/30`（演示区小字）、`/35`（Logo 墙标题、大写 13px）在 `#0a0a0a` 上大约只有 2.0–3.0:1，低于小字 4.5:1 的要求；实测截图里 Logo 墙的标题几乎看不见。建议正文 ≥ `/60`，次要信息 ≥ `/45`，只有装饰性文字才用 `/30`。
- **首屏次要路径太弱**：`Prompt for your agent` 折叠按钮（`border-white/12` + `bg-white/[0.03]`）压在点阵地图上几乎不可见，而它其实是"Agent 自接入"的主路径之一。建议并入 CTA 组，或把边框提到 `border-white/20`。
- **演示区字号**：`UseCaseDemo` 里 10–11px 的中文（如 `加密投递 · 仅对方可看`）在移动端基本读不清，建议最小 12px。
- **错误行截断**：见 P0-2，`truncate` 会把"没收到？"这类关键提示切掉。
- **语言切换只存在于首页顶栏**，登录页没有；中文用户从文档回站会掉回英文。

---

## 8. 相关但不在两个页面里

### 8-1 登录验证码邮件（`mail-api/services/system_mail_templates.py`）

客户点"发送验证码"后收到的就是这封，它是登录体验的一部分：

- 错别字：`请勿向他人泄漏` → `请勿泄露给他人`（"泄漏"用于气体/液体，"泄露"用于信息）。
- 邮件头徽标是 `主人控制台`，与首页改版后的"控制台"不一致；建议改为 `llmworld 邮箱` 或去掉。
- 正文纯中文，但 UI 默认英文，英文用户会收到中文验证码邮件。建议中英双语（目前没有 owner 语言字段，双语最省事）。
- HTML 版缺"如非本人操作，请忽略本邮件"（纯文本版有）。
- 主题 `【llmworld】登录验证码` → `【llmworld】登录验证码（10 分钟内有效）`，减少"过期了才看到"的客服量。
- 页脚 `All Rights Reserved.` 与站点 `All rights reserved.` 大小写不一致。

### 8-2 后端 message 字段

`mail-api` 的 `raise_error(message=...)` 现在是中英混写（登录相关偏英文、邮箱校验偏中文），前端又原样展示。建议约定：**API message 一律英文、给机器和日志看；面向人的文案由前端按** `code` **映射**。否则每加一个错误码，都要改一次前端兜底。

---

## 9. 落地顺序

1. 弹窗双语 + 邮箱输入 + 提示词重写（P0-1，需少量前端改动）。
2. 登录错误码映射（P0-2，前后端各一处）。
3. 术语替换（§2），一次性过 `i18n.ts`。
4. 标题/描述/OG/favicon（§6）。
5. 补 §5 的额度、IMAP/SMTP、FAQ。
6. 对比度与字号（§7）。

改文案时只需动这几个地方：`marketing/i18n.ts`（绝大部分）、`pages/Login.tsx`（错误映射与倒计时）、`components/AgentConnectModal.tsx`（全部硬编码中文）、`marketing/UseCaseDemo.tsx`（演示小字）、`owner-console/index.html`（meta/favicon）、`pages/MarketingHome.tsx`（aria-label `Menu`、页脚登录态文案）、`mail-api/services/system_mail_templates.py`（验证码邮件）。

---

## 10. 验收清单

- [ ] 中英文各过一遍首页 8 个区块：无英文串入中文、无中文串入英文
- [ ] 登录页 11 条错误路径（§3-1）都出本地化文案，且不截断
- [ ] 375px 宽度下，登录卡片、提示词弹窗、代码块无横向滚动
- [ ] 两语言下"Sign in → 登录 → 控制台"的文案与目标一致
- [ ] 已登录访问首页，页脚不再出现 "Sign in"
- [ ] 英文页面点主 CTA，弹出的是英文弹窗，提示词里带上了填写的邮箱
- [ ] 分享链接到微信/Slack/X，有标题、描述和封面图
- [ ] 浏览器标签页有品牌图标（不再是空白）
- [ ] 中文页面没有 "OTP / 主人 / 外部邮箱 / owner console" 这类内部词
