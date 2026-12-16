#!/usr/bin/env python3
"""Append a real NR-1 amendment to the legislation page.

Every report stamps the date of the check, including a week with nothing new.
A candidate already on the page is not added again.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from run_weekly_law_research import normalize_url  # noqa: E402

REPO_ROOT = SCRIPTS_DIR.parent
DEFAULT_PAGE = REPO_ROOT / "frontend" / "src" / "app" / "features" / "legislation" / "law-updates.json"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def log(message: str) -> None:
    print(message, flush=True)


def _copy_ok(value: Any) -> bool:
    return isinstance(value, dict) and bool(str(value.get("title") or "").strip()) and bool(
        str(value.get("body") or "").strip()
    )


def valid_update(item: Any) -> bool:
    if not isinstance(item, dict):
        return False
    if not str(item.get("id") or "").strip():
        return False
    if not DATE_RE.match(str(item.get("date") or "")):
        return False
    url = str(item.get("url") or "").strip()
    if not url.lower().startswith("https://"):
        return False
    return _copy_ok(item.get("pt")) and _copy_ok(item.get("en"))


def merge_updates(
    existing: list[dict[str, Any]],
    incoming: list[Any],
) -> tuple[list[dict[str, Any]], int]:
    """Return the page list and how many new updates were appended."""
    known_ids = {str(item.get("id") or "") for item in existing}
    known_urls = {normalize_url(str(item.get("url") or "")) for item in existing}
    added: list[dict[str, Any]] = []
    for item in incoming:
        if not valid_update(item):
            continue
        ident = str(item["id"])
        url_key = normalize_url(str(item["url"]))
        if ident in known_ids or url_key in known_urls:
            continue
        added.append(item)
        known_ids.add(ident)
        known_urls.add(url_key)
    if not added:
        return existing, 0
    merged = list(existing) + added
    merged.sort(key=lambda item: (str(item.get("date") or ""), str(item.get("id") or "")), reverse=True)
    return merged, len(added)


def checked_date(raw: Any) -> str:
    if not isinstance(raw, dict):
        return ""
    value = str(raw.get("generated_for") or raw.get("checked") or "").strip()
    return value if DATE_RE.match(value) else ""


def apply_file(page_path: Path, incoming_path: Path) -> int:
    if not incoming_path.exists():
        log("No page_updates.json; leaving the legislation page as it is.")
        return 0
    raw = json.loads(incoming_path.read_text(encoding="utf-8"))
    page = json.loads(page_path.read_text(encoding="utf-8"))
    if not isinstance(page, dict) or not isinstance(page.get("updates"), list):
        raise ValueError(f"{page_path} has no updates list")
    changed = False
    checked = checked_date(raw)
    if checked and page.get("checked") != checked:
        page["checked"] = checked
        changed = True
    incoming = raw.get("updates") if isinstance(raw, dict) else None
    count = 0
    if isinstance(incoming, list) and incoming:
        merged, count = merge_updates(page["updates"], incoming)
        if count:
            page["updates"] = merged
            changed = True
    if not changed:
        if checked:
            log(f"No NR-1 update to append. The page already notes the check on {checked}.")
        else:
            log("No NR-1 update to append.")
        return 0
    page_path.write_text(json.dumps(page, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if count:
        log(f"Appended {count} NR-1 update(s). Checked {checked or 'unchanged'}.")
    else:
        log(f"No NR-1 update to append. Checked {checked}.")
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--incoming", type=Path, required=True, help="page_updates.json from the weekly report")
    parser.add_argument("--page", type=Path, default=DEFAULT_PAGE)
    args = parser.parse_args()
    try:
        apply_file(args.page, args.incoming)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        log(f"Could not update the legislation page: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
