"""Send the tutorial video on WhatsApp without the company portal.

Reads a one-column contact file, the same shape as the invitation lists.
Uploads tutorial.mp4 once, then sends the template stephan_video_forca_e_luz
(pt_BR) to each phone. Prints which numbers Meta accepted and which it refused.
Does not create invitations and does not send the questionnaire.

Usage:
  py -3 scripts/send_tutorial_video.py "invitations.semicolon copy.csv"
"""

from __future__ import annotations

import sys
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "backend"))

from app.core.config import get_settings  # noqa: E402
from app.services.invitation_file import (  # noqa: E402
    InvitationFileError,
    parse_invitation_file,
    present_address,
)
from app.services.invitation_video import video_file  # noqa: E402

GRAPH_VERSION = "v26.0"
TEMPLATE_NAME = "stephan_video_forca_e_luz"
TEMPLATE_LANG = "pt_BR"
MAX_VIDEO_BYTES = 16 * 1024 * 1024


def main() -> int:
    if len(sys.argv) != 2:
        print('Usage: py -3 scripts/send_tutorial_video.py "<contact-file>"')
        return 2
    path = Path(sys.argv[1])
    if not path.is_file():
        path = REPO / sys.argv[1]
    if not path.is_file():
        print(f"File not found: {sys.argv[1]}")
        return 2

    settings = get_settings()
    token = (settings.whatsapp_token or "").strip()
    number_id = (settings.whatsapp_phone_number_id or "").strip()
    if not token or not number_id:
        print("WhatsApp is not configured. WHATSAPP_TOKEN and WHATSAPP_PHONE_NUMBER_ID are required.")
        return 1

    clip = video_file(settings)
    if clip is None:
        print("The tutorial video is not on this machine.")
        return 1
    size = clip.stat().st_size
    if size > MAX_VIDEO_BYTES:
        print(f"The tutorial video is {size} bytes. WhatsApp accepts at most 16 MB.")
        return 1

    try:
        parsed = parse_invitation_file(path.name, path.read_bytes())
    except InvitationFileError as exc:
        print(f"The file was refused: {exc.code}")
        return 1

    phones = list(parsed.phones)
    print(f"File: {path.name}")
    print(f"Phones to try: {len(phones)}")
    if parsed.invalid:
        print("Invalid, not sent:")
        for raw in parsed.invalid:
            print(f"  {raw}")
    if parsed.duplicates_in_file:
        print("Duplicates, not sent again:")
        for raw in parsed.duplicates_in_file:
            print(f"  {present_address(raw)}")
    if parsed.emails:
        print("Emails in the file, not sent (this script is WhatsApp only):")
        for raw in parsed.emails:
            print(f"  {raw}")
    if not phones:
        print("Nothing to send.")
        return 1

    print(f"Uploading {clip.name} ({size} bytes)...")
    try:
        media_id = _upload(number_id, token, clip)
    except httpx.HTTPError as exc:
        print(f"The video upload did not finish: {type(exc).__name__}")
        print("Could not receive:")
        for phone in phones:
            print(f"  {present_address(phone)} — video was not uploaded")
        return 1
    except RuntimeError as exc:
        print(f"The video upload was refused: {exc}")
        print("Could not receive:")
        for phone in phones:
            print(f"  {present_address(phone)} — video was not uploaded")
        return 1
    print("Video uploaded. Sending the template...")

    sent: list[str] = []
    failed: list[tuple[str, str]] = []
    abort = False
    for index, phone in enumerate(phones, start=1):
        label = present_address(phone)
        if abort:
            failed.append((label, "not tried, the token was refused"))
            continue
        try:
            _send(number_id, token, phone, media_id)
        except _AuthRefused:
            abort = True
            failed.append((label, "the token was refused"))
            print(f"  {index}/{len(phones)} {label} — refused")
            continue
        except Exception as exc:
            failed.append((label, str(exc)))
            print(f"  {index}/{len(phones)} {label} — refused")
            continue
        sent.append(label)
        print(f"  {index}/{len(phones)} {label} — accepted")

    print()
    print(f"Accepted by Meta: {len(sent)}")
    for label in sent:
        print(f"  {label}")
    print(f"Could not receive: {len(failed)}")
    if not failed:
        print("  none")
    for label, reason in failed:
        print(f"  {label} — {reason}")
    return 1 if failed or parsed.invalid else 0


class _AuthRefused(Exception):
    """Meta rejected the token. Further numbers are not tried."""


def _upload(number_id: str, token: str, clip: Path) -> str:
    with clip.open("rb") as handle:
        response = httpx.post(
            f"https://graph.facebook.com/{GRAPH_VERSION}/{number_id}/media",
            headers={"Authorization": f"Bearer {token}"},
            data={"messaging_product": "whatsapp", "type": "video/mp4"},
            files={"file": (clip.name, handle, "video/mp4")},
            timeout=180,
        )
    if response.status_code in (401, 403):
        raise _AuthRefused()
    if response.status_code >= 400:
        raise RuntimeError(_reason(response))
    media_id = str((response.json() or {}).get("id") or "").strip()
    if not media_id:
        raise RuntimeError("Meta did not return a media id")
    return media_id


def _send(number_id: str, token: str, phone: str, media_id: str) -> None:
    response = httpx.post(
        f"https://graph.facebook.com/{GRAPH_VERSION}/{number_id}/messages",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": phone,
            "type": "template",
            "template": {
                "name": TEMPLATE_NAME,
                "language": {"code": TEMPLATE_LANG},
                "components": [
                    {
                        "type": "header",
                        "parameters": [{"type": "video", "video": {"id": media_id}}],
                    }
                ],
            },
        },
        timeout=60,
    )
    if response.status_code in (401, 403):
        raise _AuthRefused()
    if response.status_code >= 400:
        raise RuntimeError(_reason(response))


def _reason(response: httpx.Response) -> str:
    """Status and Meta's error text. Never the token."""
    message = ""
    code = ""
    try:
        error = response.json().get("error") or {}
        message = str(error.get("message") or "").replace("\n", " ").strip()
        code = f" meta_code={error.get('code')} meta_subcode={error.get('error_subcode')}"
    except Exception:
        pass
    text = f"status={response.status_code}{code}"
    if message:
        text = f"{text} {message}"
    return text[:500]


if __name__ == "__main__":
    raise SystemExit(main())
