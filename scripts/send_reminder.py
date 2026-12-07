"""Send the reminder template cobra_resposta on WhatsApp to every phone in a contact file.

Reads the same file the list was placed from, [Section] rows included (the sections are ignored,
every phone gets the same message). Sends the approved template cobra_resposta (pt_BR), whose
one named variable {{sauda}}, in the header, is the greeting. It does not create or change invitations.

It sends nothing unless --send is given. Without it, it only says what it would do.

Usage:
  py -3 scripts/send_reminder.py invitations.forca_e_luz.sections.csv
  py -3 scripts/send_reminder.py invitations.forca_e_luz.sections.csv --only "+55 11 91234-5678" --send
  py -3 scripts/send_reminder.py invitations.forca_e_luz.sections.csv --send
  py -3 scripts/send_reminder.py invitations.forca_e_luz.sections.csv --sauda "Boa tarde" --send
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "backend"))

from app.core.config import get_settings  # noqa: E402
from app.services.invitation_file import (  # noqa: E402
    InvitationFileError,
    parse_invitation_file,
    present_address,
)
from app.services.invitation_whatsapp import (  # noqa: E402
    GREETINGS,
    REMINDER_TEMPLATE_NAME,
    WhatsAppDeliveryError,
    send_reminder,
    whatsapp_ready,
)


def main() -> int:
    args = _arguments()
    path = Path(args.file)
    if not path.is_file():
        path = REPO / args.file
    if not path.is_file():
        print(f"File not found: {args.file}")
        return 2
    try:
        parsed = parse_invitation_file(path.name, path.read_bytes())
    except InvitationFileError as exc:
        print(f"The file was refused: {exc.code}")
        return 1

    phones = list(parsed.phones)
    if args.only:
        wanted = _digits(args.only)
        phones = [phone for phone in phones if phone == wanted]
        if not phones:
            print("That number is not in the file, or is not a valid phone. Nothing to send.")
            return 1

    print(f"File: {path.name}")
    print(f"Template: {REMINDER_TEMPLATE_NAME} (pt_BR), {{{{sauda}}}} = {args.sauda!r}")
    print(f"Phones to send to: {len(phones)}")
    if parsed.sections and not args.only:
        counts = ", ".join(f"{name} {count}" for name, count in parsed.section_counts.items())
        print(f"By section: {counts}")
    if parsed.invalid:
        print(f"Invalid, not sent: {len(parsed.invalid)}")
        for raw in parsed.invalid:
            print(f"  {raw}")
    if parsed.duplicates_in_file:
        print(f"Repeated numbers, sent once: {len(parsed.duplicates_in_file)}")
    if parsed.emails:
        print(f"Emails in the file, not sent (this script is WhatsApp only): {len(parsed.emails)}")
    if not phones:
        print("Nothing to send.")
        return 1

    if not args.send:
        print()
        print("Dry run: nothing was sent. Add --send to send.")
        return 0

    settings = get_settings()
    if not whatsapp_ready(settings):
        print("WhatsApp is not configured. WHATSAPP_TOKEN and WHATSAPP_PHONE_NUMBER_ID are required.")
        return 1

    sent: list[str] = []
    failed: list[tuple[str, str, str]] = []
    abort = False
    for index, phone in enumerate(phones, start=1):
        label = present_address(phone)
        if abort:
            failed.append((phone, label, "not tried, the token was refused"))
            continue
        try:
            send_reminder(phone, args.sauda, settings)
        except WhatsAppDeliveryError:
            abort = True
            failed.append((phone, label, "the token was refused"))
            print(f"  {index}/{len(phones)} {label} — refused")
            continue
        except Exception as exc:
            failed.append((phone, label, str(exc)))
            print(f"  {index}/{len(phones)} {label} — refused")
            continue
        sent.append(label)
        print(f"  {index}/{len(phones)} {label} — accepted")

    print()
    print(f"Accepted by Meta: {len(sent)}")
    print(f"Could not receive: {len(failed)}")
    if not failed:
        print("  none")
    for _phone, label, reason in failed:
        print(f"  {label} — {reason}")
    if failed:
        print()
        print("To try only these again, save this as a file and run the script on it:")
        print("contato")
        for phone, _label, _reason in failed:
            print(f"+{phone}")
    return 1 if failed else 0


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Send the cobra_resposta reminder on WhatsApp.")
    parser.add_argument("file", help="the contact file (csv or xlsx), sections allowed")
    parser.add_argument("--sauda", default="Bom dia", choices=GREETINGS, help='the greeting (default "Bom dia")')
    parser.add_argument("--only", default="", help="send to this one number from the file, as a test")
    parser.add_argument("--send", action="store_true", help="actually send. Without it nothing is sent")
    return parser.parse_args()


def _digits(raw: str) -> str:
    return "".join(ch for ch in raw if ch.isdigit())


if __name__ == "__main__":
    raise SystemExit(main())
