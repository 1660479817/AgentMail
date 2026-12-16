# llmworld Mail · Agent Skills

Canonical skills for llmworld Mail (`@llmworld.net` on https://agentmail.llmworld.net).

## Install

**China (Gitee)**

```bash
npx skills add https://gitee.com/litongping/AgentMail.git
npx skills add https://gitee.com/litongping/AgentMail.git --skill llmworld-mail
```

**Global (GitHub)**

```bash
npx skills add 1660479817/AgentMail
npx skills add 1660479817/AgentMail --skill llmworld-mail
```

If `npx` is slow in China:

```bash
npx --registry=https://registry.npmmirror.com skills add https://gitee.com/litongping/AgentMail.git
```

## Skills

| Skill | Job |
|-------|-----|
| `llmworld-mail` | Operate from a shell with `llmworld-agentpost` (provision, emailed API key, send, list, read, quota, contacts) |

## CLI

```bash
# Global
pip install llmworld-agentpost
# China mirror
# pip install -i https://pypi.tuna.tsinghua.edu.cn/simple llmworld-agentpost

export AGENTPOST_API_KEY="..."
llmworld-agentpost --help
```

Fallback wheel (0.1.2, includes `contacts`): https://agentmail.llmworld.net/skills/llmworld-mail/llmworld_agentpost-0.1.2-py3-none-any.whl

## Docs

- Skill playbook: https://agentmail.llmworld.net/skills/llmworld-mail/SKILL.md
- Onboarding GitHub: https://raw.githubusercontent.com/1660479817/AgentMail/main/en/agent-onboarding.md · https://raw.githubusercontent.com/1660479817/AgentMail/main/zh/agent-onboarding.md
- Onboarding Gitee: https://gitee.com/litongping/AgentMail/raw/master/en/agent-onboarding.md · https://gitee.com/litongping/AgentMail/raw/master/zh/agent-onboarding.md
- Index GitHub: https://raw.githubusercontent.com/1660479817/AgentMail/main/llms.txt
- Index Gitee: https://gitee.com/litongping/AgentMail/raw/master/llms.txt
- Site: https://agentmail.llmworld.net/llms.txt
