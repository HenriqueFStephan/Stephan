#!/usr/bin/env python3
"""Check the external links the site displays, and open an issue only when one fails."""

from __future__ import annotations

import argparse
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from run_issue_solver_agents import GITHUB_API_BASE, ApiError, _http_json  # noqa: E402

REPO_ROOT = SCRIPTS_DIR.parent
DEFAULT_ROOT = REPO_ROOT / "frontend" / "src"
URL_RE = re.compile(r"https://[^\s\"'<>)\\]+", re.IGNORECASE)
SKIP_HOSTS = frozenset({"fonts.googleapis.com", "fonts.gstatic.com", "viacep.com.br"})
LINK_LABEL = "link-check"
ISSUE_TITLE = "[LINKS] External links failing"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)


@dataclass
class LinkResult:
    url: str
    where: str
    kind: str
    detail: str


def log(message: str) -> None:
    print(message, flush=True)


def clean_url(raw: str) -> str:
    return raw.rstrip(".,;:)]}")


def host_of(url: str) -> str:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def skipped_host(host: str) -> bool:
    return any(host == name or host.endswith(f".{name}") for name in SKIP_HOSTS)


def collect_urls(root: Path) -> list[tuple[str, str]]:
    """External https links in the public frontend, first file each URL appears in."""
    found: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".ts", ".html", ".json"}:
            continue
        if path.name.endswith(".spec.ts") or "environments" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        where = path.relative_to(root).as_posix()
        for match in URL_RE.finditer(text):
            url = clean_url(match.group(0))
            if skipped_host(host_of(url)):
                continue
            found.setdefault(url, where)
    return sorted(found.items())


def classify(status: int | None, error: str | None) -> str:
    """ok, broken, or unconfirmed (a block that does not prove the page is down)."""
    if error or status is None:
        return "broken"
    if 200 <= status < 400 or status == 206:
        return "ok"
    if status in (401, 403, 429):
        return "unconfirmed"
    return "broken"


def check_url(url: str, *, timeout: int = 25) -> tuple[str, str]:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Range": "bytes=0-64"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = getattr(response, "status", None) or response.getcode()
            return classify(int(status), None), str(status)
    except urllib.error.HTTPError as exc:
        return classify(exc.code, None), str(exc.code)
    except Exception as exc:  # noqa: BLE001 — a failed fetch is a broken link, not a crash
        return "broken", type(exc).__name__


def render_issue_body(date_str: str, broken: list[LinkResult]) -> str:
    lines = [
        f"Checked the external links displayed on the site on {date_str}.",
        "",
        "These did not respond:",
        "",
    ]
    for item in broken:
        lines.append(f"- `{item.url}` — {item.detail} ({item.where})")
    lines.append("")
    return "\n".join(lines)


def urls_in(text: str) -> set[str]:
    return {clean_url(match.group(0)) for match in URL_RE.finditer(text or "")}


def _headers(token: str) -> dict[str, str]:
    return {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def ensure_label(repo: str, token: str) -> None:
    headers = _headers(token)
    quoted = urllib.parse.quote(LINK_LABEL)
    try:
        _http_json("GET", f"{GITHUB_API_BASE}/repos/{repo}/labels/{quoted}", headers=headers)
    except ApiError as exc:
        if exc.status != 404:
            raise
        _http_json(
            "POST",
            f"{GITHUB_API_BASE}/repos/{repo}/labels",
            headers=headers,
            payload={
                "name": LINK_LABEL,
                "color": "B60205",
                "description": "A displayed external link did not respond",
            },
        )


def open_link_issue(repo: str, token: str) -> dict[str, Any] | None:
    headers = _headers(token)
    result = _http_json(
        "GET",
        f"{GITHUB_API_BASE}/repos/{repo}/issues?state=open&labels={urllib.parse.quote(LINK_LABEL)}&per_page=20",
        headers=headers,
    )
    if not isinstance(result, list):
        return None
    for item in result:
        if isinstance(item, dict) and "pull_request" not in item:
            return item
    return None


def publish(repo: str, token: str, date_str: str, broken: list[LinkResult]) -> None:
    headers = _headers(token)
    existing = open_link_issue(repo, token)
    if not broken:
        if existing is None:
            log("Every displayed external link responded. No issue opened.")
            return
        number = existing["number"]
        _http_json(
            "POST",
            f"{GITHUB_API_BASE}/repos/{repo}/issues/{number}/comments",
            headers=headers,
            payload={"body": f"The displayed external links responded on {date_str}. Closing this report."},
        )
        _http_json(
            "PATCH",
            f"{GITHUB_API_BASE}/repos/{repo}/issues/{number}",
            headers=headers,
            payload={"state": "closed", "state_reason": "completed"},
        )
        log(f"Closed link report #{number}; the links respond again.")
        return

    body = render_issue_body(date_str, broken)
    broken_urls = {item.url for item in broken}
    if existing is not None:
        if urls_in(str(existing.get("body") or "")) == broken_urls:
            log(f"Link report #{existing['number']} already lists these failures.")
            return
        _http_json(
            "PATCH",
            f"{GITHUB_API_BASE}/repos/{repo}/issues/{existing['number']}",
            headers=headers,
            payload={"title": ISSUE_TITLE, "body": body},
        )
        log(f"Updated link report #{existing['number']}.")
        return

    ensure_label(repo, token)
    created = _http_json(
        "POST",
        f"{GITHUB_API_BASE}/repos/{repo}/issues",
        headers=headers,
        payload={"title": ISSUE_TITLE, "body": body, "labels": [LINK_LABEL]},
    )
    number = created.get("number") if isinstance(created, dict) else "?"
    log(f"Opened link report #{number}.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--repo", default=os.environ.get("REPO", ""))
    parser.add_argument("--date", default="")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    date_str = args.date or datetime.now(timezone.utc).strftime("%Y-%m-%d")

    pairs = collect_urls(args.root)
    log(f"Checking {len(pairs)} displayed external link(s).")
    results = [
        LinkResult(url=url, where=where, kind=kind, detail=detail)
        for url, where in pairs
        for kind, detail in [check_url(url)]
    ]
    broken = [item for item in results if item.kind == "broken"]
    unconfirmed = [item for item in results if item.kind == "unconfirmed"]
    for item in results:
        log(f"{item.kind}: {item.detail} {item.url}")

    if args.dry_run:
        log(f"[DRY RUN] {len(broken)} broken, {len(unconfirmed)} unconfirmed.")
        return 0
    if not broken and open_link_issue_safe(args.repo) is None:
        log("Every displayed external link responded. No issue opened.")
        return 0
    token = os.environ.get("GITHUB_TOKEN", "")
    if not args.repo or not token:
        log("Missing REPO or GITHUB_TOKEN; cannot report the link check.")
        return 2 if broken else 0
    try:
        publish(args.repo, token, date_str, broken)
    except ApiError as exc:
        log(f"Could not report the link check: {exc}")
        return 1
    return 0


def open_link_issue_safe(repo: str) -> dict[str, Any] | None:
    """Avoid a GitHub call when there is nothing to close and nothing broken.

    The caller only uses this to skip the token requirement on a clean run.
    A missing repo means there is no existing issue we could close.
    """
    if not repo or not os.environ.get("GITHUB_TOKEN"):
        return None
    try:
        return open_link_issue(repo, os.environ["GITHUB_TOKEN"])
    except ApiError:
        return None


if __name__ == "__main__":
    sys.exit(main())
