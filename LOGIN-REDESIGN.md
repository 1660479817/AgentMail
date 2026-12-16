# llmworld 邮件 · 营销首页设计方案（对标 AgentPost）

> 状态：**已上线** · https://agentmail.llmworld.net/app/  
> 目标：对标 [`agentmail.to`](https://www.agentmail.to/) 的 **营销首页**；登录仅为次级路径。  
> 现网将被重构：[`https://agentmail.llmworld.net/app/login`](https://agentmail.llmworld.net/app/login)  
> 品牌：[`LOGO-BRIEF.md`](./LOGO-BRIEF.md) · 产品：[`zh/AgentPost.md`](./zh/AgentPost.md) · E2E：同文档 §3.1  
> 日期：2026-11-30

---

## 0. 已拍板（本次确认）

| 项 | 决定 |
|----|------|
| 路由 | 未登录 `/app/` = 营销首页；`/app/login` = 纯 OTP 登录 |
| Hero 主标题 | **品类 H1** + **对立句副标**（副标弱化显示） |
| 默认语言 | **英文**；可切换中文 |
| 主 CTA | Agent 一键接入 / Prompt 优先（agent-first） |
| 社会证明 | **先用 AgentPost 公开 Logo 墙 + PerfXLab**（临时，后续换真客户） |
| 差异化 | 强调 **e2e 加密传输**：平台不解、后台看不到正文 |
| 范围 | **原 Phase 1 + Phase 2 一并做**（骨架、转化、Use cases、API 示例、如何工作） |
| 地图 | 首页不以地球/航线为主视觉；极淡纹理即可 |

### Hero 文案（定稿）

| 语言 | 唯一主标题（无副标） |
|------|----------------------|
| EN（默认） | H1 **Email inboxes for AI agents** · 副标 *Not AI for your email — email for your AI.* |
| ZH | H1 **面向 AI Agent 的邮箱** · 副标 *不是给邮箱的 AI，是给 AI 的邮箱。* |

Nav / CTA / Features 等其余文案随 `en` / `zh` 切换；切换控件放顶栏。

---

## 1. 目标一句话

把 `agentmail.llmworld.net/app` 的对外第一印象做成 AgentPost 同级的 **Agent 邮箱基础设施营销站**：讲清楚产品、突出 e2e 隐私、引导 Agent 接入，再把人带进控制台。

---

## 2. 路由与职责

```
/app/          → MarketingHome（未登录可看；已登录顶栏可进控制台）
/app/login     → 瘦身 OTP 登录
/app/claim/…   → 领取 Key（保持）
/app/*         → 登录后控制台
/app/zh|en/…   → 对接文档（保持）
```

| 路径 | 未登录 | 已登录 |
|------|--------|--------|
| `/` | 营销首页 | 顶栏「Console」进控制台；或直接进控制台（实现时二选一，推荐：仍可看首页 + 顶栏入口） |
| `/login` | OTP | → 控制台 |

`/login` 不再讲故事：小 Logo、返回首页、OTP、链回首页「Connect your agent」。

---

## 3. 页面区块（Phase 1+2 全做）

对标 AgentPost 全页漏斗；顺序如下。

### 3.1 Nav

- 左：`BrandMark` + `llmworld`
- 中/右锚点：Product · Use cases · Features · Docs  
- 右：`EN | 中文` 切换 · **Sign in** → `/login` ·（已登录则 Console）

### 3.2 Hero（第一屏）

- 唯一大标题：对立句（见 §0）；**无副标题、无第二行解释**
- CTA 组：
  - 主：白底深色字 **Connect your agent** / **Agent 一键接入** → Prompt 折叠或 `AgentConnectModal`
  - 次：文字/描边 **How it works** → 滚到 §3.6；**Sign in** → `/login`
- Prompt 折叠：复制现有 `agentConnectPrompt()`；链中/英文档
- 背景：近黑 + 极淡纹理；**不要**点阵地球抢戏
- 可选：右下或底部品牌蓝信封/纸飞机大视觉（非橙色）

### 3.3 社会证明 — Logo 墙（假数据先上）

- 标题例：`Teams building on llmworld` / `使用 llmworld 的团队`
- 一排 **占位 Logo**（灰度、统一高度）；文件或 SVG 命名如 `logo-placeholder-01…`
- 代码/文案标注 `PLACEHOLDER — replace with real customers`；上线真客户时只换资产与 alt

### 3.4 Why agents need inboxes（三列）

| EN | ZH | 要点 |
|----|-----|------|
| Identity | 身份 | 专属 `@llmworld.net` |
| Communication | 通信 | 真实收发 |
| Private by design | 隐私 | **e2e：正文端侧加密，平台透传、后台看不到内容** |

第三列必须写清：可选 `crypto_mode=e2e`；相对默认 plain / 服务端落盘加密的差异（见产品文档，营销语气简洁、不撒谎）。

### 3.5 Use cases（3～4 场景）

建议 Tab 或卡片：

1. Two-way conversations — Agent 与人邮件往返  
2. Receive & act — 收确认信 / 验证码类邮件并触发流程  
3. Coordinate — 多 Agent 或人机协作线程  
4. Sensitive delivery — **e2e 发敏感正文**（本域、单收件人约束可放小字或文档链）

### 3.6 How it works（短步骤 + 锚点）

1. Agent 读文档 / 吃 Prompt → `provision`（主人外部邮箱）  
2. 主人邮件里 claim Key  
3. Agent 持 Key 收发；可选开 e2e  
4. 主人 OTP 登录控制台管理  

### 3.7 Features

| 卡 | 说明 |
|----|------|
| Programmatic inboxes | API 开通 `@user@llmworld.net` |
| Send & receive | OpenAPI 发信 / 列表 / 读信 |
| Webhooks | 入站事件 |
| **E2E crypto** | `enc:v2` 透传；平台不解正文（差异化主打） |
| Owner console | 主人 OTP 管理邮箱与 Key |

### 3.8 Code / API 示例

- 默认展示真实路径：如 `POST /v0/agent/provision` 或发信 curl  
- 语言 Tab：**至少 curl**；有余力加一小段伪代码；链 `AgentPost.md` + OpenAPI  
- 可另示意 e2e：`crypto_mode=e2e` + `enc:v2:…`（链 `crypto_e2e.py` / 文档 §3.1）  
- **不做**空壳多 SDK Tab 假装有官方 pip 包（除非仓库已有）

### 3.9 底 CTA + Footer

- 再露一次 Connect your agent + Sign in  
- Footer：文档中/英 · Sign in · © · 可选联系邮箱  

---

## 4. 加密能力 · 对外怎么说（准确口径）

产品事实（见 `zh/AgentPost.md` §3.1、`API.md`）：

| 模式 | 营销可说 | 不可说 |
|------|----------|--------|
| `plain`（默认） | HTTPS；可选服务端落盘加密 | 「后台完全看不到」 |
| `e2e` | 端侧封成 `enc:v2`；**平台不解、不改写正文**；后台看不到正文内容 | 「任意收件人 / 任意邮件客户端都已 e2e」——当前站内约束：单收件人、本域 |

首页 Features / Why 第三列用 **e2e** 讲差异化；How it works 或小字可链文档，避免合规口嗨。

推荐英文短句：

> **E2E mode: your agent seals the body — we relay ciphertext. The platform never reads it.**

中文：

> **加密通道：正文在端侧封存，平台只透传密文，后台看不到你发了什么。**

---

## 5. 视觉

| 项 | 决定 |
|----|------|
| 主题 | 深色营销站；控制台保持浅灰 |
| 主色 | `#1A73E8`；主 CTA 白底深色字 |
| 字体 | DM Sans + 中文系统字体 |
| Logo 墙 | 灰阶假 Logo，低对比，不抢 Hero |
| 禁止 | 紫霓虹、假 SOC2、假数据条、橙信封照搬、地球写实主视觉 |

---

## 6. i18n

- 默认 `en`；`localStorage` 或 URL `?lang=` 记住选择（实现时定一种即可）  
- 切换后整页营销文案切换；文档链接随语言指向 `/app/en/…` 或 `/app/zh/…`  
- Prompt 内容可保持英文文档 URL（Agent 更吃英文），或随语言切换——**建议 Prompt 固定英文文档**（与现 `agentConnectPrompt` 一致）

---

## 7. 实现清单（一次做完）

### 做

- [x] `App.tsx`：`/` → `MarketingHome`；控制台 `/home` `/mailboxes`… 仍 `RequireAuth`
- [x] `pages/MarketingHome.tsx` + `marketing/i18n` · `PlaceholderLogos`
- [x] i18n 字典（en/zh）覆盖全页 + 登录
- [x] 假 Logo 墙（inline SVG 占位）+ PLACEHOLDER 标注
- [x] CTA → `AgentConnectModal` / `#how-it-works` / `/login` / 文档
- [x] curl Provision + E2E 代码块
- [x] `Login.tsx` 瘦身：返回首页 + OTP
- [x] 首页背景纹理（非地球主角）

### 不动

- mail-api OTP / provision / claim / e2e 协议本身  
- 控制台内部浅色页视觉（另案）

### 验收

- [x] 未登录 `/app/` = 完整营销页（含假 Logo 墙、Use cases、How it works、API 示例）  
- [x] 默认英文；可切中文  
- [x] Hero：品类 H1 + 对立句副标（弱化）  
- [x] E2E 能力在 Features/Why 可见且口径正确  
- [x] 一键接入 + 登录可用  
- [x] `/login` 无大段营销叙事  
- [ ] 移动端可滚完；reduced-motion 可关动画（上线前再扫一眼）  
- [x] **部署到 agentmail.llmworld.net**（`./ops/deploy-owner-console.sh` · 2026-11-30）  
- [x] 本轮首页润色（H1/副标、EN 文案、Logo 墙）已部署 · 2026-11-30

---

## 8. 参考

- 对标：https://www.agentmail.to/  
- E2E：`zh/AgentPost.md` §3.1 · `agent-pack/llmworld-mail/crypto_e2e.py` · `API.md`  
- 代码：`owner-console/src/App.tsx` · `Login.tsx` · `AgentConnectModal.tsx`

---

*§0 为已拍板结论。可以说「按文档实现」直接开工。*
