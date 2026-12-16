# 本机隔离测试（Iso）

不连 Mailu、不用生产库。Mock SMTP / Mailu，独立 SQLite 在 `compat/iso/.work/`。

## 跑一次

```bash
cd AgentMail
./compat/iso/run_iso_tests.sh
```

覆盖：MCP `tools/list`、provision→Key 捕获、whoami、inboxes、capabilities、配额、发信/读信/回复/标已读、通讯录 CRUD、webhooks、threads、轮换/删箱预览、agent-openapi。

## 上线门禁

`./ops/deploy-mail-api-nas.sh` **默认先跑 iso**，失败则拒绝同步。

紧急跳过（不推荐）：

```bash
SKIP_ISO_TEST=1 ./ops/deploy-mail-api-nas.sh
```

## 约定

**新功能上线前必须先过 iso。** 新增 MCP/CLI/扩展 API 时，在 `test_agent_surface.py` 补用例后再部署。
