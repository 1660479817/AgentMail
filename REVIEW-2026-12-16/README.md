# AgentMail 全面检查（2026-12-16）

> 审核对象：仓库 `AgentMail/` 全量（控制面、主人/运营控制台、运维脚本、Agent CLI、compat）  
> 方式：源码静态审查 + 与 [REVIEW-2026-12-06](../REVIEW-2026-12-06/) 对照  
> 原则：本目录只新增文档，不修改业务代码；未对生产做破坏性攻击验证

## 交付物

| 文档 | 内容 |
|------|------|
| [全面检查报告.md](./全面检查报告.md) | P0/P1/P2 缺陷清单、根因、修复对照（§11） |
| [isolation_recheck.py](./isolation_recheck.py) | §6 隔离复验脚本（临时 SQLite + TestClient，不碰生产） |
| [隔离复验结果.md](./隔离复验结果.md) | 最近一次脚本跑分 |

## 一句话结论

最严重的是：**跨租户读写（IDOR）**、**任意邮箱 ingest 投毒**、**配额 `0`=无限却会清空邮箱 / 前端语义相反**、**Agent OTP 可重置次数爆破**。除 E2E 文案外已修；§6 隔离复验 **12/12 PASS**。

## 怎么跑隔离复验

```bash
cd AgentMail/mail-api
.venv/bin/python ../REVIEW-2026-12-16/isolation_recheck.py
```

脚本会：建临时库 → mock Mailu/SMTP → 造租户 A/B/VIP → 测 IDOR / ingest / VIP 不清空 / 配额 0 拒绝 / 并发幂等。
