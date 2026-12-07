"""Send one invitation link per phone on WhatsApp.

The business number is +55 19 99591-4369. Meta's Cloud API sends a template,
because the company starts the conversation. The template name is
send_link_form, language pt_BR, and the named variable {{linkform}} is
the full link. A named variable must be sent with its name. The wording to
approve is in docs/MANUAL_STEPS.md. The tutorial video goes first, as the
template stephan_video_forca_e_luz (pt_BR) with the video as its header
and no variable in the body. Tokens are not logged.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import httpx

from app.core.config import Settings, get_settings
from app.services.invitation_mail import invitation_link
from app.services.invitation_video import video_link

log = logging.getLogger(__name__)

GRAPH_VERSION = "v26.0"
TEMPLATE_NAME = "send_link_form"
TEMPLATE_LANG = "pt_BR"
TEMPLATE_VARIABLE = "linkform"
# The reminder to someone who has not answered. The greeting is the named variable {{sauda}} in the
# template's HEADER ("Olá! {{sauda}}!"). The body and the footer are fixed text with no variable, and
# there is no button: the person's link is the one already sent, and the text says so.
REMINDER_TEMPLATE_NAME = "cobra_resposta"
REMINDER_TEMPLATE_LANG = "pt_BR"
REMINDER_VARIABLE = "sauda"
GREETINGS = ("Bom dia", "Boa tarde", "Boa noite")
# Brazil has had no daylight saving since 2019, so a fixed offset is the clock the greeting follows.
_BRASILIA = timezone(timedelta(hours=-3))
VIDEO_TEMPLATE_NAME = "stephan_video_forca_e_luz"
VIDEO_TEMPLATE_LANG = "pt_BR"


class WhatsAppNotConfigured(Exception):
    """The Cloud API token or the phone number id is missing."""


class WhatsAppDeliveryError(Exception):
    """Meta rejected the token. Further numbers in this batch will not be tried."""


class ChannelsNotConfigured(Exception):
    """The file needs email and WhatsApp, and neither channel is ready."""


def whatsapp_ready(settings: Settings | None = None) -> bool:
    current = settings or get_settings()
    return bool((current.whatsapp_token or "").strip() and (current.whatsapp_phone_number_id or "").strip())


def build_payload(phone: str, link: str) -> dict:
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": phone,
        "type": "template",
        "template": {
            "name": TEMPLATE_NAME,
            "language": {"code": TEMPLATE_LANG},
            "components": [
                {
                    "type": "body",
                    "parameters": [{"type": "text", "parameter_name": TEMPLATE_VARIABLE, "text": link}],
                }
            ],
        },
    }


def greeting_at(moment: datetime) -> str:
    """The greeting the reminder opens with, by the clock in Brasília."""
    hour = moment.astimezone(_BRASILIA).hour
    if 5 <= hour < 12:
        return GREETINGS[0]
    if 12 <= hour < 18:
        return GREETINGS[1]
    return GREETINGS[2]


def build_reminder_payload(phone: str, greeting: str) -> dict:
    """The reminder template, with the greeting as the one named variable of its header. Refuses any other greeting."""
    if greeting not in GREETINGS:
        raise ValueError("greeting must be one of: " + ", ".join(GREETINGS))
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": phone,
        "type": "template",
        "template": {
            "name": REMINDER_TEMPLATE_NAME,
            "language": {"code": REMINDER_TEMPLATE_LANG},
            "components": [
                {
                    "type": "header",
                    "parameters": [{"type": "text", "parameter_name": REMINDER_VARIABLE, "text": greeting}],
                }
            ],
        },
    }


def send_reminder(phone: str, greeting: str, settings: Settings | None = None) -> None:
    """Send the reminder to one number. Raises WhatsAppDeliveryError when Meta refuses the token,
    and RuntimeError (status and Meta code only) for any other refusal."""
    current = settings or get_settings()
    if not whatsapp_ready(current):
        raise WhatsAppNotConfigured()
    _post(current, build_reminder_payload(phone, greeting))


def build_video_payload(phone: str, link: str) -> dict:
    """The tutorial video. The template has the video as its header and no variable in the body."""
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": phone,
        "type": "template",
        "template": {
            "name": VIDEO_TEMPLATE_NAME,
            "language": {"code": VIDEO_TEMPLATE_LANG},
            "components": [
                {
                    "type": "header",
                    "parameters": [{"type": "video", "video": {"link": link}}],
                }
            ],
        },
    }


def deliver_whatsapp(
    pairs: list[tuple[str, str]], kind: str = "form"
) -> tuple[list[tuple[str, str]], list[str]]:
    """Send each (phone, token). Return the pairs that were accepted, and the numbers that were not.

    kind is "form" for the questionnaire link, "video" for the tutorial video and "reminder" for
    the reminder template, which carries no link: the link is the one already sent.
    """
    if not pairs:
        return [], []
    current = get_settings()
    if not whatsapp_ready(current):
        raise WhatsAppNotConfigured()
    sent: list[tuple[str, str]] = []
    failed: list[str] = []
    abort = False
    greeting = greeting_at(datetime.now(timezone.utc))
    for phone, token in pairs:
        if abort:
            failed.append(phone)
            continue
        try:
            if kind == "video":
                _post(current, build_video_payload(phone, video_link(token, current)))
            elif kind == "reminder":
                _post(current, build_reminder_payload(phone, greeting))
            else:
                _post(current, build_payload(phone, invitation_link(token, current)))
        except WhatsAppDeliveryError:
            log.warning("whatsapp invitation was refused: auth")
            abort = True
            failed.append(phone)
            continue
        except Exception as exc:
            log.warning("whatsapp invitation was refused: %s %s", type(exc).__name__, exc)
            failed.append(phone)
            continue
        sent.append((phone, token))
    return sent, failed


def _post(settings: Settings, payload: dict) -> None:
    number_id = settings.whatsapp_phone_number_id.strip()
    response = httpx.post(
        f"https://graph.facebook.com/{GRAPH_VERSION}/{number_id}/messages",
        headers={"Authorization": f"Bearer {settings.whatsapp_token.strip()}"},
        json=payload,
        timeout=30,
    )
    if response.status_code in (401, 403):
        raise WhatsAppDeliveryError()
    if response.status_code >= 400:
        raise RuntimeError(_meta_reason(response))


def _meta_reason(response: httpx.Response) -> str:
    """The HTTP status and Meta's error code, for the log. Never the token or the number."""
    code = ""
    try:
        error = response.json().get("error") or {}
        code = f" meta_code={error.get('code')} meta_subcode={error.get('error_subcode')}"
    except Exception:
        pass
    return f"status={response.status_code}{code}"
