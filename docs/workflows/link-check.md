# Public links

**YAML:** [`.github/workflows/check-public-links.yml`](../../.github/workflows/check-public-links.yml)

**Script:** [`scripts/check_public_links.py`](../../scripts/check_public_links.py)

Runs after the [weekly law report](./weekly-law-report.md), including when that report found nothing. It requests every external `https` link displayed in the public frontend. Address lookup, web fonts, and test files are not links a visitor follows, so they are skipped.

A link that does not respond (for example a missing page or a connection failure) opens one GitHub issue labeled `link-check`, or updates that issue if it is already open. The same failures do not open a second issue. A response of 401, 403, or 429 is recorded in the job log and is not treated as a broken page. When every displayed link responds again, the open issue is closed.

The label keeps the issue solver from treating the report as a coding task.
