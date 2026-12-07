"""Send one invitation link per new address.

The message carries the link and nothing else about the person. Tokens are not
logged. If the SMTP settings are missing, nothing is stored as invited.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from functools import lru_cache
from pathlib import Path

from app.core.config import Settings, get_settings

log = logging.getLogger(__name__)

_LOCKUP = Path(__file__).resolve().parents[1] / "assets" / "brand" / "stephan-lockup.png"
_LOCKUP_CID = "stephan-lockup"


class MailNotConfigured(Exception):
    """SMTP host, username, or password is missing."""


class MailDeliveryError(Exception):
    """The server rejected the login or the connection."""


def smtp_ready(settings: Settings | None = None) -> bool:
    current = settings or get_settings()
    password = _password(current)
    return bool(current.smtp_host and current.smtp_username and password)


def invitation_link(token: str, settings: Settings | None = None) -> str:
    current = settings or get_settings()
    origin = (current.public_app_url or "https://stephan.net.br").rstrip("/")
    return f"{origin}/tool?t={token}"


_COPY = {
    "form": {
        "subject": "Stephan — link para o questionário",
        "title": "Questionário das condições de trabalho",
        "lead": "Este é o seu link para o questionário das condições de trabalho.",
        "button": "Abrir o questionário",
    },
    "video": {
        "subject": "Stephan — vídeo antes do questionário",
        "title": "Um vídeo antes do questionário",
        "lead": "Assista a este vídeo curto. Ele explica como responder ao questionário das condições de trabalho.",
        "button": "Assistir ao vídeo",
    },
    # The same words as the WhatsApp reminder (template cobra_resposta). The button carries the
    # person's own link again, which WhatsApp cannot do in that template.
    "reminder": {
        "subject": "Stephan — lembrete do questionário",
        "title": "Você já respondeu o questionário?",
        "lead": (
            "Você já respondeu o questionário de riscos psicossociais? Se não, ainda dá tempo! "
            "É só clicar no botão abaixo, demora uns 10 minutos. "
            "Caso já tenha respondido, fica nosso agradecimento!"
        ),
        "button": "Abrir o questionário",
    },
}


def build_invitation_message(
    recipient: str, token: str, settings: Settings | None = None, kind: str = "form"
) -> EmailMessage:
    """The form link. kind="video" is the link to the tutorial video, kind="reminder" the reminder."""
    current = settings or get_settings()
    sender = (current.smtp_from or current.smtp_username).strip()
    if kind == "video":
        from app.services.invitation_video import video_link

        link = video_link(token, current)
    else:
        link = invitation_link(token, current)
    copy = _COPY.get(kind, _COPY["form"])
    message = EmailMessage()
    message["Subject"] = copy["subject"]
    message["From"] = sender
    message["To"] = recipient
    message.set_content(_plain(link, copy))
    message.add_alternative(_html(link, copy), subtype="html")
    attach_lockup(message)
    return message


def deliver_invitations(
    pairs: list[tuple[str, str]], kind: str = "form"
) -> tuple[list[tuple[str, str]], list[str]]:
    """Send each (email, token). Return the pairs that left, and the addresses that did not.

    kind is "form" for the questionnaire link, "video" for the tutorial video and "reminder" for
    the reminder. All three leave from the same sender.
    """
    if not pairs:
        return [], []
    current = get_settings()
    if not smtp_ready(current):
        raise MailNotConfigured()
    try:
        smtp = _open_smtp(current)
    except Exception as exc:
        log.warning("invitation mail could not sign in: %s", type(exc).__name__)
        raise MailDeliveryError() from exc
    sent: list[tuple[str, str]] = []
    failed: list[str] = []
    try:
        for recipient, token in pairs:
            try:
                smtp.send_message(build_invitation_message(recipient, token, current, kind))
            except Exception as exc:
                log.warning("invitation mail was refused: %s", type(exc).__name__)
                failed.append(recipient)
                continue
            sent.append((recipient, token))
    finally:
        try:
            smtp.quit()
        except Exception:
            pass
    return sent, failed


def notify_consulting(subject: str, body: str) -> bool:
    """Mail the practice. A missing address or a refused send leaves the caller’s record in place."""
    current = get_settings()
    recipient = (current.consulting_notify_to or "").strip()
    if not recipient or not smtp_ready(current):
        return False
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = (current.smtp_from or current.smtp_username).strip()
    message["To"] = recipient
    message.set_content(body)
    try:
        smtp = _open_smtp(current)
        smtp.send_message(message)
        smtp.quit()
    except Exception as exc:
        log.warning("consulting notice was not sent: %s", type(exc).__name__)
        return False
    return True


def lockup_available() -> bool:
    return bool(_lockup_bytes())


def attach_lockup(message: EmailMessage) -> None:
    """Attach the wordmark to the HTML part already on the message."""
    lockup = _lockup_bytes()
    if not lockup:
        return
    html_part = message.get_payload()[-1]
    html_part.add_related(lockup, maintype="image", subtype="png", cid=f"<{_LOCKUP_CID}>")
    image = html_part.get_payload()[-1]
    image.replace_header("Content-Disposition", "inline")


def deliver_one(message: EmailMessage) -> None:
    """Send one message. Raises when SMTP is missing or the server refuses it."""
    current = get_settings()
    if not smtp_ready(current):
        raise MailNotConfigured()
    try:
        smtp = _open_smtp(current)
    except Exception as exc:
        log.warning("account mail could not sign in: %s", type(exc).__name__)
        raise MailDeliveryError() from exc
    try:
        smtp.send_message(message)
    except Exception as exc:
        log.warning("account mail was refused: %s", type(exc).__name__)
        raise MailDeliveryError() from exc
    finally:
        try:
            smtp.quit()
        except Exception:
            pass


def _open_smtp(current: Settings) -> smtplib.SMTP:
    """Port 465 is implicit SSL. Other ports, including 587, upgrade with STARTTLS."""
    if current.smtp_port == 465:
        smtp: smtplib.SMTP = smtplib.SMTP_SSL(current.smtp_host, current.smtp_port, timeout=30)
        smtp.ehlo()
    else:
        smtp = smtplib.SMTP(current.smtp_host, current.smtp_port, timeout=30)
        smtp.ehlo()
        smtp.starttls()
        smtp.ehlo()
    smtp.login(current.smtp_username, _password(current))
    return smtp


def _password(settings: Settings) -> str:
    return (settings.smtp_password or "").replace(" ", "")


def _plain(link: str, copy: dict[str, str] | None = None) -> str:
    copy = copy or _COPY["form"]
    return (
        "stephan\n\n"
        f"{copy['title']}\n\n"
        f"{copy['lead']}\n\n"
        f"{link}\n\n"
        "O link é só seu. Não o reencaminhe.\n"
    )


def _html(link: str, copy: dict[str, str] | None = None) -> str:
    copy = copy or _COPY["form"]
    mark = ""
    if _lockup_bytes():
        mark = (
            f'<img src="cid:{_LOCKUP_CID}" width="104" alt="Stephan" '
            'style="display:block;width:104px;height:auto;border:0;margin:0 0 28px;">'
        )
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
</head>
<body style="margin:0;padding:0;background:#f7f4ec;">
  <div style="display:none;max-height:0;overflow:hidden;">{copy['lead']}</div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f7f4ec;">
    <tr>
      <td align="center" style="padding:48px 24px;">
        <table role="presentation" width="480" cellpadding="0" cellspacing="0" style="width:480px;max-width:480px;">
          <tr>
            <td style="padding:0;font-family:'Source Sans 3',Helvetica,Arial,sans-serif;color:#1c2b33;text-align:left;">
              {mark}
              <h1 style="margin:0 0 12px;font-family:Outfit,'Source Sans 3',Helvetica,Arial,sans-serif;font-size:28px;line-height:1.15;font-weight:500;letter-spacing:-0.03em;color:#0f3f62;">{copy['title']}</h1>
              <p style="margin:0 0 28px;font-size:18px;line-height:1.5;color:#1c2b33;">{copy['lead']}</p>
              <table role="presentation" cellpadding="0" cellspacing="0">
                <tr>
                  <td bgcolor="#0f3f62" style="border-radius:999px;background:#0f3f62;">
                    <a href="{link}" style="display:inline-block;padding:14px 22px;font-family:'Source Sans 3',Helvetica,Arial,sans-serif;font-size:16px;line-height:1;color:#f7f4ec;text-decoration:none;border-radius:999px;">{copy['button']}</a>
                  </td>
                </tr>
              </table>
              <p style="margin:28px 0 0;font-size:15px;line-height:1.5;color:#5c6b73;">O link é só seu. Não o reencaminhe.</p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""


@lru_cache(maxsize=1)
def _lockup_bytes() -> bytes:
    try:
        return _LOCKUP.read_bytes()
    except OSError:
        log.warning("invitation lockup is missing")
        return b""
