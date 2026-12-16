# Workflow notes

| Workflow | What it does | Secret |
|----------|----------------|--------|
| [Deploy site](./deploy-lightsail.md) | Builds the site and copies it to Lightsail when `frontend/**` or `backend/**` lands on `main` | `LIGHTSAIL_HOST`, `LIGHTSAIL_SSH_KEY` |
| [Weekly law report](./weekly-law-report.md) | Looks for an NR-1 amendment. A week with none publishes nothing | `CURSOR_API_KEY` |
| [Legislation page](./law-page.md) | Appends that amendment to `/legislacao` when there is one | — |
| [Public links](./link-check.md) | Opens an issue only when a displayed external link does not respond | — |
| [AI agent](./ai-agent.md) | Cloud agent for `solve`, `[CORRECTION]`, and `[POST]` | `CURSOR_API_KEY` |

`/studio` files an issue with the `solve` label, so the agent runs when the token is configured.

A comment that starts with `[POST]` on an issue labeled `law-research` asks the agent to write a briefing in `docs/research/`.
