# Deprecated / removed

旧「邀请码开户 / admin.db 运营 API」整套已删除。

- 开户请走 AgentMail：`POST /v0/agent/sign-up` → `/v0/agent/human` → `/v0/agent/verify` → `/v0/inboxes`
- 运营台只读：`/v0/extensions/llmworld/ops`（读 `mail_api.db`）
- 若服务器上仍有历史 `/opt/mail-admin-api/admin.db`，仅作一次性迁入源（**不会迁 invites**），迁完可备份删除
