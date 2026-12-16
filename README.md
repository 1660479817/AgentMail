# llmworld 邮件后端

> 公网入口：`https://agentmail.llmworld.net` · 默认域：`@llmworld.net`  
> 文档：**本文 = 项目目标与架构** · [zh/AgentPost.md](./zh/AgentPost.md) = Agent 最小子集（中文） · [en/AgentPost.md](./en/AgentPost.md) = English · [API.md](./API.md) = 全量接口 · [DATABASE.md](./DATABASE.md) = 库表 · [OPS.md](./OPS.md) = 运维 · [CHANGELOG.md](./CHANGELOG.md) = 变更

---

## 当前阶段在做什么

本仓库是在建设一套**自建邮局 + HTTP 控制面**，阶段目标是：

1. **邮局能力完整**：真实收发、存储、IMAP/SMTP、域名与投递信誉（底层 [Mailu](https://github.com/Mailu/Mailu)）。
2. **HTTP API 与上游 AgentMail 全量线级兼容**：路径、资源模型、字段对齐上游 `/v0`（黄金契约见 `specs/agentmail.openapi.json`；上游产品见 [agentmail.to](https://www.agentmail.to/)）。
3. **在兼容层之上做 llmworld 扩展**：配额、运营台、内部投递钩子等（前缀 `/v0/extensions/llmworld`）。开户推荐：`POST /v0/agent/provision` → 主人邮箱正文下发 API Key；旧 OTP（`sign-up` → `human` → `verify` → `inboxes`）仍保留暂不用。

**客户侧 Agent 接入（AgentPost）：** 人类复制提示词 → Agent 读文档 / 用 CLI + Skill 自助开通。（托管 MCP 暂不对客宣传。）

| 入口 | 公网 |
|------|------|
| 粘贴文案 | 控制台「一键接入」（`AgentConnectModal`） |
| 文档索引 | https://agentmail.llmworld.net/llms.txt |
| Onboarding | `/zh\|en/agent-onboarding.md` |
| CLI | `pip install llmworld-agentpost`（备用 wheel 见 skills 目录） |
| Skill | 国内 `npx skills add https://gitee.com/litongping/AgentMail.git` · 全球 `npx skills add 1660479817/AgentMail` · `/skills/llmworld-mail/SKILL.md` |
| API 子集 | [zh/AgentPost.md](./zh/AgentPost.md) |

端到端 Secret Chat 仍不在当前默认路径。

---

## 产品能力快照（llmworld 已落地）

| 能力 | 要点 |
|------|------|
| **额度** | `default`（注册默认）/ `pro` / `vip` / `custom`（模板 `services/plans.py`）；ops `PATCH .../plan` 改档；自助升档暂未开 |
| **限额** | 总额在主账号；日发/存储可分配到各邮箱（新建默认 50/天，存储按剩余槽位均分）。default：**2 / 300 / 1GiB**；pro：**5 / 1500 / 10GiB**；vip：**无限邮箱 / 无限日发与存储（0 哨兵）**；单邮箱日发硬顶 500（vip 邮箱可用 0 绕过）；日新收件人限制已关闭 |
| **保留** | **7 天**：读 API 过滤；日清硬删（cron + 进程兜底） |
| **存储腾位** | 发信/入站超配额时 **删最旧、保最新** 再写入 |
| **落盘加密** | 服务端托管 AES-GCM（类 Telegram 云聊天）；正文/附件密文落盘；**非** E2E |
| **主人开通** | `provision` + 一次性 claim 链接发到外部 `human_email`；旧 OTP 路径保留 |
| **邮件策略** | local-part 规则与保留字、删箱退役、附件/收件人上限、冷启动 unsubscribe、入站认证失败剥壳、bounce 自动 block |

详情见 [DATABASE.md](./DATABASE.md)、[API.md](./API.md) §2、[OPS.md](./OPS.md)。

---

## 一句话架构

| 层 | 跑在哪 | 干什么 |
|----|--------|--------|
| **公网入口** | 华为云边缘 | TLS、Nginx 反代、邮件端口隧道、出网 Postfix 中继；**不存**邮件正文 / 附件 / 业务 SQLite |
| **控制面** `mail-api` | NAS（与 Mailu 同机） | AgentPost 控制面（兼容 AgentMail `/v0`）、消息投影库、入站 IMAP 同步、扩展与运营 API |
| **邮局面** Mailu | NAS | 真实 SMTP/IMAP、邮箱存储、出网投递 |

```
Internet ──► 华为 Nginx/TLS
               ├─ /v0 /specs /compat /health /internal ──隧道 :18091──► mail-api(NAS)
               └─ 25/465/587/993/... ──隧道──► Mailu(NAS)
                                                    │
                              mail-api IMAP sync ◄──┤（本机回路）
                              mail-api SMTP 提交 ──►┤
                                                    ▼
                              Mailu RELAY ──► 华为 Postfix :2525 ──► 互联网
```

- **邮件实体真相**只在 Mailu（含 `Sent` / `INBOX`）；API 投影库仅在 NAS。
- 华为只转发，云盘不应再增长 `mail_api.db` / `attachments`。
- Webmail 已关闭；人类客户端看信走 IMAP/SMTP（用户名=邮箱，密码=API Key）。

---

## 接口分层（读 API.md 前先看这个）

| 层 | 前缀 | 含义 |
|----|------|------|
| **兼容标准面** | `/v0/*`（不含 extensions） | 应对齐上游 AgentMail 的**全部**公开 HTTP API + 文档中的 IMAP/SMTP 约定 |
| **llmworld 扩展** | `/v0/extensions/llmworld/*` | 我们自己的能力，不要求上游 SDK 认识 |
| **运营** | `/v0/extensions/llmworld/ops/*`、网页 `/ops/` | 平台内部，不进兼容清单 |
| **内部** | `/internal/*` | 邮局鉴权 / 投递钩子，不对公网业务调用方 |

机器可读全量：线上 `GET /specs/openapi.json`（发布版）与仓库 `specs/agentmail.openapi.json`（上游快照）。

兼容进度可看：`GET /compat/status`。

---

## 仓库结构

| 路径 | 说明 |
|------|------|
| `mail-api/` | 控制面服务（唯一业务库 `mail_api.db`，表结构见 [DATABASE.md](./DATABASE.md)） |
| `admin-api/` | **已退役**（见目录内 DEPRECATED.md；仅作历史/一次性迁库源） |
| `ops-console/` | 运营台前端（`/ops/`） |
| `owner-console/` | 主人控制台前端（OTP 登录、邮箱/Key/联系人） |
| `ops/` | 部署与巡检（含 `cleanup-retention.sh`） |
| `specs/` | OpenAPI（AsyncAPI / WebSocket 已下线） |
| `compat/` | 兼容冒烟 / E2E |
| `overrides/` | Mailu 覆盖配置 |
| `agent-pack/llmworld-mail/` | Agent 侧 CLI + Skill（`llmworld-agentpost` 命令；见包内 README） |

---

## 下一步工作重心

1. 对照 [API.md](./API.md) 兼容清单与 `/compat/status`，把仍是骨架/差异的上游接口补实。  
2. 稳住邮局链路（开户、收信 sync、投递事件、限流与信誉）。  
3. 迭代扩展与运营能力（运营台改档 UI、主人控制台体验等）。  
4. 迭代 Agent 文档与 Skill；可选平台内 E2E 不在当前默认路径。

主人控制台：`https://agentmail.llmworld.net/app/`（外部邮箱 OTP；与 `/ops/` 运营台分离）。

Agent 子集见 [zh/AgentPost.md](./zh/AgentPost.md)。运维见 [OPS.md](./OPS.md)。库表见 [DATABASE.md](./DATABASE.md)（**改 schema 必须同步更新**）。变更见 [CHANGELOG.md](./CHANGELOG.md)。
