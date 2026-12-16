# Legislation page

**YAML:** [`.github/workflows/update-law-page.yml`](../../.github/workflows/update-law-page.yml)

**Script:** [`scripts/apply_law_page.py`](../../scripts/apply_law_page.py)

Runs when the [weekly law report](./weekly-law-report.md) finishes successfully. It reads that run's `page_updates.json`. A real NR-1 amendment that is not already on `/legislacao` is appended to `frontend/src/app/features/legislation/law-updates.json`. The same file's `checked` date is set to the report date even when the week has nothing new, and that change is committed. The Lightsail deploy then publishes the page.
