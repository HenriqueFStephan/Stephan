# Weekly law report

**YAML:** [`.github/workflows/weekly-law-research.yml`](../../.github/workflows/weekly-law-research.yml)

**Script:** [`scripts/run_weekly_law_research.py`](../../scripts/run_weekly_law_research.py)

**Secret:** `CURSOR_API_KEY`

Runs Mondays 06:30 UTC, or on demand. A Cursor cloud agent looks for a relevant official change from the past month: a portaria or Diário Oficial republication that changes the text of NR-1 or the date a wording takes effect, or a Supreme Court decision that suspends, restores, or limits sanctions under NR-1.

Guides, Q&A, manuals, questionnaires, journal articles, and procedural steps that leave the text and the sanctions unchanged are out. If the week has nothing of that kind, the agent must return an empty list. The workflow then opens no issue and writes an empty `page_updates.json`. It does not invent an update to fill the week.

An accepted instrument becomes a GitHub issue titled `[RESEARCH] NR-1 update {date}` with labels `law-research` and `research`. Those labels keep the issue solver from treating the digest as a coding task. The same run's artifact feeds the [legislation page](./law-page.md). The [link check](./link-check.md) runs after this workflow whether or not an amendment was found.

The catalog `agents/data/discovered_sources.json` records accepted instruments so the next week skips them.

Comment `[POST]` plus the source name on that issue to file a briefing under `docs/research/`.
