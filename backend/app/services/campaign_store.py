"""Store invitation lists and anonymous HSE answers for one company at a time.

The answer write does not take an email, a token, or an invitation id.
The invitation is marked submitted in the same transaction, after the lookup
by token hash, and that id is not copied onto the answer.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from psycopg.types.json import Json

from app.services.form_pricing import UNIT_CENTS, quote_forms, require_method
from app.services.invitation_file import FileIssue, ParsedInvitations, present_address
from app.services.invitation_mail import (
    MailDeliveryError,
    MailNotConfigured,
    deliver_invitations,
    smtp_ready,
)
from app.services.invitation_video import video_ready
from app.services.invitation_whatsapp import (
    ChannelsNotConfigured,
    WhatsAppDeliveryError,
    WhatsAppNotConfigured,
    deliver_whatsapp,
    whatsapp_ready,
)

# Anexo B codes stored on hse_responses. The Portuguese sentences live in the form.
# Keep this aligned with frontend/src/app/features/tool/profile.ts.
DEMOGRAPHIC_FIELDS: dict[str, tuple[str, ...]] = {
    "age_band": ("18_24", "25_34", "35_44", "45_54", "55_64", "65_plus"),
    "gender": ("female", "male", "undisclosed"),
    "education": (
        "fundamental_incomplete",
        "fundamental_complete",
        "high_school_incomplete",
        "high_school",
        "higher_incomplete",
        "higher_complete",
        "postgraduate",
        "fundamental",
    ),
    "economic_sector": (
        "manufacturing",
        "retail",
        "services",
        "health",
        "education",
        "it",
        "construction",
        "transport",
        "agribusiness",
        "public_admin",
        "other",
    ),
    "org_size": ("micro", "small", "medium", "large", "unknown"),
    "employment_bond": ("clt", "public_statute", "autonomous_pj", "intern_apprentice", "other"),
    "tenure_org": ("lt_1", "y1_3", "y4_10", "gt_10"),
    "tenure_profession": ("lt_1", "y1_5", "y6_15", "gt_15"),
    "work_shift": ("day_fixed", "night_fixed", "rotating", "flexible"),
    "leadership": ("yes", "no"),
    "region": ("north", "northeast", "center_west", "southeast", "south"),
}
# Questions still on the form. Older columns stay in DEMOGRAPHIC_FIELDS so a
# stored row can keep them, and a new form may omit them.
REQUIRED_DEMOGRAPHIC_KEYS = frozenset()
DEMOGRAPHIC_COLUMNS = tuple(DEMOGRAPHIC_FIELDS)

# Identifiers we already refused. This is not the list of demographic fields.
BLOCKED_DEMOGRAPHIC_KEYS = frozenset(
    {
        "name",
        "nome",
        "full_name",
        "email",
        "e-mail",
        "mail",
        "job",
        "job_title",
        "jobtitle",
        "cargo",
        "funcao",
        "função",
        "token",
        "link_token",
        "ip",
        "invitation_id",
        "invitation",
    }
)

ITEM_COLUMNS = tuple(f"i{number:02d}" for number in range(1, 36))

# The form goes at least this long after its video, so the person gets them in order.
VIDEO_LEAD = timedelta(seconds=60)
# How far ahead the company may schedule a send.
MAX_SCHEDULE_AHEAD = timedelta(days=365)
# The reminder goes out at least this long after the form, so people have time to answer first.
REMINDER_GAP = timedelta(days=2)
# The three steps of a round, in the order they go out.
STEPS = ("video", "form", "reminder")
# A list is paid when its charge is one of these. skipped is the internal account's own release.
PAID_STATUSES = ("skipped", "paid")
# A message that came due this recently is still on its way. Older ones are failures.
_FAILURE_GRACE = timedelta(minutes=5)
# The automatic pass stops retrying a failure after this long. The retry button has no limit.
AUTO_RETRY_WINDOW = timedelta(hours=24)
# Postgres advisory lock key so only one send pass runs at a time.
_DUE_LOCK = 7_203_041


class NoOpenRound(Exception):
    """This company has no open round to attach the list or the answer to."""


class UnknownInvitation(Exception):
    """No invitation has this token."""


class RoundHasUnsent(Exception):
    """The open round still has forms that have not left, so closing it would strand them."""

    def __init__(self, count: int) -> None:
        super().__init__(count)
        self.count = count


class InvitationAlreadySubmitted(Exception):
    """This link was already used."""


class DemographicRejected(Exception):
    """A demographic payload tried to carry an identifier or a nested value."""


def ensure_open_round(conn, company_id) -> None:
    """Open rodada-1 when this company has never had a round.

    A company that already closed a wave is left without an open round.
    Opening the next wave is a separate step.
    """
    conn.execute(
        """
        INSERT INTO company_rounds (id, company_id, label, opened_on)
        SELECT %s, %s, 'rodada-1', CURRENT_DATE
        WHERE NOT EXISTS (
            SELECT 1 FROM company_rounds WHERE company_id = %s
        )
        """,
        (uuid4(), company_id, company_id),
    )


_TRAILING_NUMBER = re.compile(r"^(.*?)(\d+)$")


def next_round_label(existing: set[str], latest: str) -> str:
    """The label after `latest`: the number at its end goes up by one ("4" -> "5", "rodada-1" -> "rodada-2").

    A label with no number at its end continues as "rodada-N". A label already taken is skipped.
    """
    match = _TRAILING_NUMBER.match(latest)
    if match:
        prefix, number = match.group(1), int(match.group(2))
    else:
        prefix, number = "rodada-", len(existing)
    while True:
        number += 1
        candidate = f"{prefix}{number}"
        if candidate not in existing:
            return candidate


def close_round_and_open_next(conn, company_id) -> dict[str, Any]:
    """Close this company's open round and open the next one, in one step.

    The next label continues the last one. Both dates are today. A company whose rounds
    are all closed (so it has no open one) just gets the next round opened. A company that
    never had a round raises NoOpenRound. Forms that were placed but have not been sent
    stay tied to the round they were placed in, so closing then raises RoundHasUnsent
    and changes nothing: send them (or retry the failed ones) first.
    """
    # One close at a time per company, so two clicks cannot open two rounds.
    conn.execute("SELECT id FROM companies WHERE id = %s FOR UPDATE", (company_id,))
    rounds = conn.execute(
        """
        SELECT id, label, closed_on
        FROM company_rounds
        WHERE company_id = %s
        ORDER BY opened_on DESC, created_at DESC
        """,
        (company_id,),
    ).fetchall()
    if not rounds:
        raise NoOpenRound()
    current = next((row for row in rounds if row["closed_on"] is None), None)
    if current is not None:
        unsent = conn.execute(
            """
            SELECT count(*) AS n
            FROM invitations
            WHERE round_id = %s AND status = 'pending' AND sent_at IS NULL
            """,
            (current["id"],),
        ).fetchone()["n"]
        if unsent:
            raise RoundHasUnsent(int(unsent))
        conn.execute("UPDATE company_rounds SET closed_on = CURRENT_DATE WHERE id = %s", (current["id"],))
    label = next_round_label({row["label"] for row in rounds}, (current or rounds[0])["label"])
    conn.execute(
        "INSERT INTO company_rounds (id, company_id, label, opened_on) VALUES (%s, %s, %s, CURRENT_DATE)",
        (uuid4(), company_id, label),
    )
    return {"closed_label": current["label"] if current is not None else None, "opened_label": label}


def preview_invitations(conn, company_id, parsed: ParsedInvitations) -> dict[str, Any]:
    """Price the new addresses on this file. Does not store them and does not send."""
    ensure_open_round(conn, company_id)
    _company_id, round_id, _round_label = _open_round(conn, company_id)
    existing: set[str] = set()
    for row in conn.execute(
        "SELECT channel, email, phone FROM invitations WHERE round_id = %s",
        (round_id,),
    ).fetchall():
        address = _row_address(row)
        if address:
            existing.add(address)
    contacts = list(parsed.emails) + list(parsed.phones)
    already = [address for address in contacts if address in existing]
    fresh = [address for address in contacts if address not in existing]
    quote = quote_forms(len(fresh))
    return {
        "forms": quote["forms"],
        "unit_cents": quote["unit_cents"],
        "total_cents": quote["total_cents"],
        "provisional": True,
        "methods": quote["methods"],
        "ignored_empty": parsed.ignored_empty,
        "duplicates_in_file": _show(parsed.duplicates_in_file),
        "already_invited": _show(already),
        "invalid": parsed.invalid,
        **file_report(parsed, already),
    }


def file_report(parsed: ParsedInvitations, already: list[str]) -> dict[str, Any]:
    """What the company sees when a file is placed: contacts per section, and the issues.

    An issue carries the number or email and the sections, never a name: the file has none.
    already is the stored form of the addresses this round already has.
    """
    issues: list[FileIssue] = list(parsed.issues)
    for address in already:
        section = parsed.section_by_address.get(address)
        issues.append(FileIssue("already_invited", present_address(address), [section] if section else []))
    return {
        "sections": parsed.section_report(),
        "outside_section": parsed.outside_section,
        "issues": [
            {"code": item.code, "value": item.value, "sections": item.sections, "count": item.count}
            for item in issues
        ],
    }


def add_invitations(
    conn,
    company_id,
    filename: str,
    parsed: ParsedInvitations,
    method: str | None = None,
    skipped: bool = False,
) -> dict[str, Any]:
    """Store new addresses whose channel is ready. Nothing is sent here.

    The list is held until the company chooses when the video and the form go
    out (see release_invitations). An address already in this round, whether
    held, scheduled or sent, is not added again. A channel that is not
    configured does not get a new row.
    """
    ensure_open_round(conn, company_id)
    company_id, round_id, round_label = _open_round(conn, company_id)
    existing: set[str] = set()
    for row in conn.execute(
        "SELECT channel, email, phone FROM invitations WHERE round_id = %s",
        (round_id,),
    ).fetchall():
        address = _row_address(row)
        if address:
            existing.add(address)
    contacts = [("email", address) for address in parsed.emails] + [
        ("whatsapp", address) for address in parsed.phones
    ]
    already: list[str] = []
    fresh: list[tuple[str, str]] = []
    for channel, address in contacts:
        if address in existing:
            already.append(address)
        else:
            fresh.append((channel, address))
    send_fresh = [(channel, address) for channel, address in fresh if _channel_ready(channel)]
    blocked_fresh = [(channel, address) for channel, address in fresh if not _channel_ready(channel)]
    if fresh and not send_fresh:
        _raise_unconfigured({channel for channel, _address in fresh})

    upload_id = conn.execute(
        """
        INSERT INTO invitation_uploads (id, company_id, round_id, source_name, format)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING id
        """,
        (uuid4(), company_id, round_id, _source_name(filename), parsed.format),
    ).fetchone()["id"]
    for channel, address in send_fresh:
        token = secrets.token_urlsafe(32)
        email = address if channel == "email" else None
        phone = address if channel == "whatsapp" else None
        conn.execute(
            """
            INSERT INTO invitations (
                id, company_id, round_id, upload_id, email, phone, channel,
                link_token, link_token_hash, status, section
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending', %s)
            """,
            (
                uuid4(),
                company_id,
                round_id,
                upload_id,
                email,
                phone,
                channel,
                token,
                hashlib.sha256(token.encode("utf-8")).hexdigest(),
                parsed.section_by_address.get(address),
            ),
        )
    quote = quote_forms(len(send_fresh), method)
    charge_id = uuid4()
    status = "skipped" if skipped else ("method_chosen" if method else "quoted")
    conn.execute(
        """
        INSERT INTO form_charges (
            id, company_id, round_id, upload_id, forms, unit_cents, total_cents,
            provisional, method, status
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, true, %s, %s)
        """,
        (
            charge_id,
            company_id,
            round_id,
            upload_id,
            quote["forms"],
            quote["unit_cents"],
            quote["total_cents"],
            method,
            status,
        ),
    )
    quote["charge_id"] = str(charge_id)
    conn.commit()

    return {
        "round_label": round_label,
        "accepted": len(send_fresh),
        "ignored_empty": parsed.ignored_empty,
        "duplicates_in_file": _show(parsed.duplicates_in_file),
        "already_invited": _show(already),
        "invalid": parsed.invalid,
        "not_sent": [],
        "not_configured": _show([address for _channel, address in blocked_fresh]),
        "quote": quote,
        **file_report(parsed, already),
    }


class ChargeNotFound(Exception):
    """This company has no charge with that id."""


def choose_form_charge(conn, company_id, charge_id, method: str) -> dict:
    """Record the method. Does not debit and does not read a recipient account."""
    chosen = require_method(method)
    row = conn.execute(
        """
        UPDATE form_charges
        SET method = %s, status = 'method_chosen'
        WHERE id = %s
          AND company_id = %s
        RETURNING forms
        """,
        (chosen, charge_id, company_id),
    ).fetchone()
    if row is None:
        raise ChargeNotFound()
    conn.commit()
    quote = quote_forms(row["forms"], chosen)
    quote["charge_id"] = str(charge_id)
    return quote


class VideoNotConfigured(Exception):
    """The tutorial video file is not on the server."""


class NothingToSend(Exception):
    """This round has no saved addresses waiting to be sent."""


class BadSchedule(Exception):
    """The times are not allowed. code is form_before_video, too_far or too_soon.

    earliest is the first moment the step would be accepted, when there is one.
    """

    def __init__(self, code: str, earliest: datetime | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.earliest = earliest


class PaymentNotReady(Exception):
    """The open round has a list that is not paid yet, so no step can go out."""


class StepBlocked(Exception):
    """A step was asked for out of order. code is video_first, form_first or later_step_planned."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def release_invitations(
    conn,
    company_id,
    video_at: datetime | None = None,
    form_at: datetime | None = None,
    now: datetime | None = None,
    with_video: bool = True,
) -> dict[str, Any]:
    """Choose when the held addresses get the video and the form.

    Nothing leaves here. The send step (process_due) picks each message up when
    its time comes. None means now. The video may be days ahead. The form is
    never earlier than the video, and it only goes after the video has gone.

    with_video=False is the admin's form-only send: no video is stored for these
    people, the form is due now, and the video file does not have to exist.
    """
    moment = now or datetime.now(timezone.utc)
    if with_video:
        video_when: datetime | None = _aware(video_at) if video_at is not None else moment
        form_when = _aware(form_at) if form_at is not None else video_when
        if video_when < moment:
            video_when = moment
        if form_when < video_when:
            raise BadSchedule("form_before_video")
        if form_when > moment + MAX_SCHEDULE_AHEAD or video_when > moment + MAX_SCHEDULE_AHEAD:
            raise BadSchedule("too_far")
        if not video_ready():
            raise VideoNotConfigured()
    else:
        video_when = None
        form_when = moment
    ensure_open_round(conn, company_id)
    _company_id, round_id, _label = _open_round(conn, company_id)
    # A row whose video was already planned on its own (plan_step) is left alone by the
    # video-and-form send, so it cannot overwrite that time. The form-only send takes it.
    held_only = " AND video_due_at IS NULL" if with_video else ""
    channels = {
        row.get("channel") or "email"
        for row in conn.execute(
            f"SELECT channel FROM invitations WHERE round_id = %s AND form_due_at IS NULL{held_only}",
            (round_id,),
        ).fetchall()
    }
    if not channels:
        raise NothingToSend()
    missing = {channel for channel in channels if not _channel_ready(channel)}
    if missing:
        _raise_unconfigured(missing)
    people = conn.execute(
        f"""
        UPDATE invitations
        SET video_due_at = %s, form_due_at = %s
        WHERE round_id = %s
          AND form_due_at IS NULL{held_only}
        """,
        (video_when, form_when, round_id),
    ).rowcount
    conn.commit()
    return {
        "people": people,
        "video_at": video_when.isoformat() if video_when is not None else None,
        "form_at": form_when.isoformat(),
        "immediate": (video_when or form_when) <= moment + timedelta(seconds=1),
    }


def payment_state(conn, round_id) -> dict[str, Any]:
    """Whether this round's lists are paid.

    ready: every list that created forms is paid, or was released by the internal account.
    pending: at least one list is not. none: the round has no priced list, which is how a round
    placed before charges existed looks, and there is nothing to pay. forms and total_cents are
    what is still owed while pending, and the whole round once it is ready.
    """
    rows = conn.execute(
        "SELECT forms, unit_cents, total_cents, status FROM form_charges WHERE round_id = %s AND forms > 0",
        (round_id,),
    ).fetchall()
    if not rows:
        return {"status": "none", "forms": 0, "unit_cents": UNIT_CENTS, "total_cents": 0}
    owed = [row for row in rows if row["status"] not in PAID_STATUSES]
    counted = owed or rows
    return {
        "status": "pending" if owed else "ready",
        "forms": sum(int(row["forms"]) for row in counted),
        "unit_cents": int(counted[0]["unit_cents"]),
        "total_cents": sum(int(row["total_cents"]) for row in counted),
    }


def require_paid(conn, company_id) -> None:
    """Raise PaymentNotReady when a list of the open round is not paid yet."""
    _company_id, round_id, _label = _open_round(conn, company_id)
    if payment_state(conn, round_id)["status"] == "pending":
        raise PaymentNotReady()


def _require_channels(rows: list[dict]) -> None:
    channels = {row.get("channel") or "email" for row in rows}
    missing = {channel for channel in channels if not _channel_ready(channel)}
    if missing:
        _raise_unconfigured(missing)


def plan_step(
    conn,
    company_id,
    step: str,
    when: datetime | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Choose when one step goes out: the video, the form, or the reminder. Nothing leaves here.

    Each step is planned on its own. The video goes to the people who have no video time yet. The
    form goes to the people whose form time is empty, and only once all of them have a video
    time, never earlier than it. The reminder goes to the people who have a form time, never
    sooner than REMINDER_GAP after the form. None means now. The send pass (process_due) sends
    each message when its time comes. A list that is not paid blocks every step.
    """
    if step not in STEPS:
        raise ValueError(step)
    moment = now or datetime.now(timezone.utc)
    ensure_open_round(conn, company_id)
    _company_id, round_id, _label = _open_round(conn, company_id)
    if payment_state(conn, round_id)["status"] == "pending":
        raise PaymentNotReady()
    target = _aware(when) if when is not None else moment
    if target < moment:
        target = moment
    if target > moment + MAX_SCHEDULE_AHEAD:
        raise BadSchedule("too_far")

    if step == "video":
        rows = conn.execute(
            "SELECT channel FROM invitations WHERE round_id = %s AND video_due_at IS NULL AND form_due_at IS NULL",
            (round_id,),
        ).fetchall()
        if not rows:
            raise NothingToSend()
        if not video_ready():
            raise VideoNotConfigured()
        _require_channels(rows)
        people = conn.execute(
            """
            UPDATE invitations SET video_due_at = %s
            WHERE round_id = %s AND video_due_at IS NULL AND form_due_at IS NULL
            """,
            (target, round_id),
        ).rowcount
    elif step == "form":
        rows = conn.execute(
            "SELECT channel, video_due_at FROM invitations WHERE round_id = %s AND form_due_at IS NULL",
            (round_id,),
        ).fetchall()
        if not rows:
            raise NothingToSend()
        if any(row["video_due_at"] is None for row in rows):
            raise StepBlocked("video_first")
        latest_video = max(row["video_due_at"] for row in rows)
        if target < latest_video:
            raise BadSchedule("form_before_video", latest_video)
        _require_channels(rows)
        people = conn.execute(
            "UPDATE invitations SET form_due_at = %s WHERE round_id = %s AND form_due_at IS NULL",
            (target, round_id),
        ).rowcount
    else:
        rows = conn.execute(
            """
            SELECT channel, sent_at, form_due_at FROM invitations
            WHERE round_id = %s AND form_due_at IS NOT NULL AND reminder_due_at IS NULL
            """,
            (round_id,),
        ).fetchall()
        if not rows:
            waiting_for_form = conn.execute(
                "SELECT 1 FROM invitations WHERE round_id = %s AND form_due_at IS NULL LIMIT 1",
                (round_id,),
            ).fetchone()
            if waiting_for_form:
                raise StepBlocked("form_first")
            raise NothingToSend()
        earliest = max(row["sent_at"] or row["form_due_at"] for row in rows) + REMINDER_GAP
        if target < earliest:
            raise BadSchedule("too_soon", earliest)
        _require_channels(rows)
        people = conn.execute(
            """
            UPDATE invitations SET reminder_due_at = %s
            WHERE round_id = %s AND form_due_at IS NOT NULL AND reminder_due_at IS NULL
            """,
            (target, round_id),
        ).rowcount
    conn.commit()
    return {
        "step": step,
        "people": people,
        "at": target.isoformat(),
        "immediate": target <= moment + timedelta(seconds=1),
    }


def cancel_step(conn, company_id, step: str, now: datetime | None = None) -> dict[str, Any]:
    """Take back a step that is planned for later. A step that is already on its way cannot be.

    Steps are taken back in reverse: the video only while no form time depends on it, and the
    form only while no reminder does. Raises NothingToSend when there is nothing planned to cancel.
    """
    if step not in STEPS:
        raise ValueError(step)
    moment = now or datetime.now(timezone.utc)
    _company_id, round_id, _label = _open_round(conn, company_id)
    if step == "video":
        if conn.execute(
            """
            SELECT 1 FROM invitations
            WHERE round_id = %s AND video_sent_at IS NULL AND video_due_at > %s AND form_due_at IS NOT NULL
            LIMIT 1
            """,
            (round_id, moment),
        ).fetchone():
            raise StepBlocked("later_step_planned")
        people = conn.execute(
            """
            UPDATE invitations SET video_due_at = NULL
            WHERE round_id = %s AND video_sent_at IS NULL AND video_due_at > %s AND form_due_at IS NULL
            """,
            (round_id, moment),
        ).rowcount
    elif step == "form":
        if conn.execute(
            """
            SELECT 1 FROM invitations
            WHERE round_id = %s AND sent_at IS NULL AND form_due_at > %s AND reminder_due_at IS NOT NULL
            LIMIT 1
            """,
            (round_id, moment),
        ).fetchone():
            raise StepBlocked("later_step_planned")
        people = conn.execute(
            """
            UPDATE invitations SET form_due_at = NULL
            WHERE round_id = %s AND sent_at IS NULL AND form_due_at > %s AND reminder_due_at IS NULL
            """,
            (round_id, moment),
        ).rowcount
    else:
        people = conn.execute(
            """
            UPDATE invitations SET reminder_due_at = NULL
            WHERE round_id = %s AND reminder_sent_at IS NULL AND reminder_due_at > %s
            """,
            (round_id, moment),
        ).rowcount
    if not people:
        raise NothingToSend()
    conn.commit()
    return {"step": step, "people": people}


def process_due(
    conn,
    company_id=None,
    now: datetime | None = None,
    max_age: timedelta | None = None,
) -> dict[str, int]:
    """Send every video, form and reminder whose time has come.

    A video goes first. A form goes only after its video was sent and the
    VIDEO_LEAD gap has passed, so the person gets them in that order. A reminder
    goes only to someone whose form already left. A channel
    that is not configured is skipped and tried again on the next pass. Only one
    pass runs at a time, so a second worker cannot send the same message twice.
    max_age keeps the automatic pass from retrying an old failure forever: a
    message that came due longer ago than that waits for the company's retry.
    """
    moment = now or datetime.now(timezone.utc)
    locked = conn.execute("SELECT pg_try_advisory_lock(%s) AS ok", (_DUE_LOCK,)).fetchone()["ok"]
    if not locked:
        conn.rollback()
        return {"videos": 0, "forms": 0, "reminders": 0}
    try:
        videos = _send_due(conn, "video", company_id, moment, max_age)
        forms = _send_due(conn, "form", company_id, moment, max_age)
        reminders = _send_due(conn, "reminder", company_id, moment, max_age)
    finally:
        conn.rollback()
        conn.execute("SELECT pg_advisory_unlock(%s)", (_DUE_LOCK,))
        conn.commit()
    return {"videos": videos, "forms": forms, "reminders": reminders}


def _send_due(conn, kind: str, company_id, moment: datetime, max_age: timedelta | None = None) -> int:
    scope = "" if company_id is None else "AND company_id = %s"
    oldest = moment - (timedelta(days=36500) if max_age is None else max_age)
    if kind == "video":
        # No form time is needed: the video step can be planned before the form step.
        condition = """
            video_due_at IS NOT NULL
            AND video_due_at <= %s
            AND video_due_at > %s
            AND video_sent_at IS NULL
            AND sent_at IS NULL
        """
        params: list[Any] = [moment, oldest]
        order = "video_due_at, created_at"
    elif kind == "reminder":
        condition = """
            reminder_due_at IS NOT NULL
            AND reminder_due_at <= %s
            AND reminder_due_at > %s
            AND reminder_sent_at IS NULL
            AND sent_at IS NOT NULL
        """
        params = [moment, oldest]
        order = "reminder_due_at, created_at"
    else:
        condition = """
            form_due_at IS NOT NULL
            AND form_due_at <= %s
            AND form_due_at > %s
            AND sent_at IS NULL
            AND (video_due_at IS NULL OR (video_sent_at IS NOT NULL AND video_sent_at <= %s))
        """
        params = [moment, oldest, moment - VIDEO_LEAD]
        order = "form_due_at, created_at"
    if company_id is not None:
        params.append(company_id)
    rows = conn.execute(
        f"""
        SELECT channel, email, phone, link_token
        FROM invitations
        WHERE {condition}
          {scope}
        ORDER BY {order}
        """,
        params,
    ).fetchall()
    pending: list[tuple[str, str, str]] = []
    for row in rows:
        channel = row.get("channel") or "email"
        address = _row_address(row)
        if address and _channel_ready(channel):
            pending.append((address, row["link_token"], channel))
    if not pending:
        return 0
    sent, _failed = _deliver_pending(conn, pending, kind, moment)
    return len(sent)


def retry_unsent(conn, company_id) -> dict[str, Any]:
    """Try again for the addresses in the open round whose message is due and never left."""
    _company_id, round_id, _label = _open_round(conn, company_id)
    rows = _due_unsent(conn, round_id, datetime.now(timezone.utc), grace=timedelta(0))
    ready = [row for row in rows if _channel_ready(row.get("channel") or "email")]
    stuck = {row.get("channel") or "email" for row in rows if not _channel_ready(row.get("channel") or "email")}
    if rows and not ready and stuck:
        _raise_unconfigured(stuck)
    moment = datetime.now(timezone.utc)
    done = process_due(conn, company_id=company_id, now=moment)
    remaining = _due_unsent(conn, round_id, moment, grace=timedelta(0))
    return {
        "sent": done["forms"],
        "not_sent": _show([_row_address(row) for row in remaining if _row_address(row)]),
    }


def dispatch_unsent(conn) -> int:
    """One pass over every company. The API runs it at start and then every minute."""
    done = process_due(conn, max_age=AUTO_RETRY_WINDOW)
    return done["videos"] + done["forms"] + done["reminders"]


def _due_unsent(conn, round_id, moment: datetime, grace: timedelta | None = None) -> list[dict]:
    """Rows whose form time came, at least `grace` ago, and whose form has not left."""
    wait = _FAILURE_GRACE if grace is None else grace
    return conn.execute(
        """
        SELECT channel, email, phone, link_token
        FROM invitations
        WHERE round_id = %s
          AND form_due_at IS NOT NULL
          AND form_due_at <= %s
          AND sent_at IS NULL
        ORDER BY created_at
        """,
        (round_id, moment - wait),
    ).fetchall()


def _deliver_pending(
    conn,
    pairs: list[tuple[str, str, str]],
    kind: str = "form",
    moment: datetime | None = None,
) -> tuple[list[tuple[str, str]], list[str]]:
    """Send pairs that are already stored. Mark the ones that left, then commit that mark.

    kind is "form", "video" or "reminder". A video is marked in video_sent_at, a form in sent_at,
    a reminder in reminder_sent_at.
    """
    if not pairs:
        return [], []
    email_pairs = [(address, token) for address, token, channel in pairs if channel == "email"]
    phone_pairs = [(address, token) for address, token, channel in pairs if channel == "whatsapp"]
    sent: list[tuple[str, str]] = []
    failed: list[str] = []
    if email_pairs:
        try:
            email_sent, email_failed = deliver_invitations(email_pairs, kind)
        except (MailDeliveryError, MailNotConfigured):
            email_sent, email_failed = [], [address for address, _token in email_pairs]
        sent.extend(email_sent)
        failed.extend(email_failed)
    if phone_pairs:
        try:
            phone_sent, phone_failed = deliver_whatsapp(phone_pairs, kind)
        except (WhatsAppDeliveryError, WhatsAppNotConfigured):
            phone_sent, phone_failed = [], [address for address, _token in phone_pairs]
        sent.extend(phone_sent)
        failed.extend(phone_failed)
    mark_sent(conn, sent, kind, moment)
    return sent, failed


def _channel_ready(channel: str) -> bool:
    if channel == "whatsapp":
        return whatsapp_ready()
    return smtp_ready()


def _row_address(row: dict) -> str | None:
    channel = row.get("channel") or "email"
    if channel == "whatsapp":
        return row.get("phone") or None
    return row.get("email") or None


def _raise_unconfigured(channels: set[str]) -> None:
    if channels == {"email"}:
        raise MailNotConfigured()
    if channels == {"whatsapp"}:
        raise WhatsAppNotConfigured()
    raise ChannelsNotConfigured()


def _show(addresses: list[str]) -> list[str]:
    return [present_address(address) for address in addresses]


def mark_sent(
    conn,
    sent: list[tuple[str, str]],
    kind: str = "form",
    moment: datetime | None = None,
) -> None:
    """Record that a message left. A form sets sent_at and a video sets video_sent_at."""
    column = {"video": "video_sent_at", "reminder": "reminder_sent_at"}.get(kind, "sent_at")
    when = moment or datetime.now(timezone.utc)
    for _address, token in sent:
        conn.execute(
            f"""
            UPDATE invitations
            SET {column} = %s
            WHERE link_token = %s
              AND {column} IS NULL
            """,
            (when, token),
        )
    if sent:
        conn.commit()


def _aware(value: datetime) -> datetime:
    """A time with no zone is read as UTC. The browser sends one with its offset."""
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def list_invitations(conn, company_id) -> dict[str, Any]:
    """Participation for this company's open round.

    Counts stay aggregate. The only addresses returned are the ones whose
    message was due and has not left, so the company can retry that same link.
    held counts the saved addresses that have no send time yet. scheduled
    groups the others by the time their video and their form go out.
    """
    _company_id, round_id, round_label = _open_round(conn, company_id)
    moment = datetime.now(timezone.utc)
    row = conn.execute(
        """
        SELECT
          count(*) FILTER (WHERE status = 'pending') AS waiting,
          count(*) FILTER (WHERE status = 'submitted') AS responded,
          count(*) FILTER (WHERE form_due_at IS NULL) AS held
        FROM invitations
        WHERE round_id = %s
        """,
        (round_id,),
    ).fetchone()
    unsent = _show(
        sorted(
            address
            for address in (_row_address(item) for item in _due_unsent(conn, round_id, moment))
            if address
        )
    )
    scheduled = [
        {
            "video_at": item["video_due_at"].isoformat() if item["video_due_at"] else None,
            "form_at": item["form_due_at"].isoformat(),
            "people": int(item["people"]),
        }
        for item in conn.execute(
            """
            SELECT video_due_at, form_due_at, count(*) AS people
            FROM invitations
            WHERE round_id = %s
              AND sent_at IS NULL
              AND form_due_at IS NOT NULL
              AND form_due_at > %s
            GROUP BY video_due_at, form_due_at
            ORDER BY form_due_at, video_due_at
            """,
            (round_id, moment - _FAILURE_GRACE),
        ).fetchall()
    ]
    waiting = int(row["waiting"])
    responded = int(row["responded"])
    invited = waiting + responded
    responded_percent = _percent(responded, invited)
    waiting_percent = None if responded_percent is None else 100 - responded_percent
    return {
        "round_label": round_label,
        "invited": invited,
        "responded_percent": responded_percent,
        "waiting_percent": waiting_percent,
        "unsent": unsent,
        "held": int(row["held"]),
        "scheduled": scheduled,
        "video_ready": video_ready(),
        "payment": payment_state(conn, round_id),
        "steps": _step_states(conn, round_id),
    }


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _step_states(conn, round_id) -> dict[str, Any]:
    """Where each step of the open round stands, as counts of people and times. No addresses.

    waiting: planned and not yet sent. sent: already sent. unplanned: no time chosen yet.
    ready: the people a plan_step call would take now (the form needs a video time first, the
    reminder needs a form time). next_at: the earliest time still waiting. earliest: the first
    time a plan_step call would accept, when there is a limit.
    """
    row = conn.execute(
        """
        SELECT
          count(*) AS total,
          count(*) FILTER (WHERE video_due_at IS NOT NULL AND video_sent_at IS NULL) AS v_waiting,
          count(*) FILTER (WHERE video_sent_at IS NOT NULL) AS v_sent,
          count(*) FILTER (WHERE video_due_at IS NULL AND form_due_at IS NULL) AS v_unplanned,
          min(video_due_at) FILTER (WHERE video_due_at IS NOT NULL AND video_sent_at IS NULL) AS v_next,
          count(*) FILTER (WHERE form_due_at IS NOT NULL AND sent_at IS NULL) AS f_waiting,
          count(*) FILTER (WHERE sent_at IS NOT NULL) AS f_sent,
          count(*) FILTER (WHERE form_due_at IS NULL) AS f_unplanned,
          count(*) FILTER (WHERE form_due_at IS NULL AND video_due_at IS NOT NULL) AS f_ready,
          min(form_due_at) FILTER (WHERE form_due_at IS NOT NULL AND sent_at IS NULL) AS f_next,
          max(video_due_at) FILTER (WHERE form_due_at IS NULL AND video_due_at IS NOT NULL) AS f_earliest,
          count(*) FILTER (WHERE reminder_due_at IS NOT NULL AND reminder_sent_at IS NULL) AS r_waiting,
          count(*) FILTER (WHERE reminder_sent_at IS NOT NULL) AS r_sent,
          count(*) FILTER (WHERE reminder_due_at IS NULL) AS r_unplanned,
          count(*) FILTER (WHERE form_due_at IS NOT NULL AND reminder_due_at IS NULL) AS r_ready,
          min(reminder_due_at) FILTER (WHERE reminder_due_at IS NOT NULL AND reminder_sent_at IS NULL) AS r_next,
          max(COALESCE(sent_at, form_due_at)) FILTER (
            WHERE form_due_at IS NOT NULL AND reminder_due_at IS NULL
          ) AS r_basis
        FROM invitations
        WHERE round_id = %s
        """,
        (round_id,),
    ).fetchone()
    reminder_basis = row["r_basis"]
    return {
        "total": int(row["total"]),
        "video": {
            "waiting": int(row["v_waiting"]),
            "sent": int(row["v_sent"]),
            "unplanned": int(row["v_unplanned"]),
            "ready": int(row["v_unplanned"]),
            "next_at": _iso(row["v_next"]),
            "earliest": None,
        },
        "form": {
            "waiting": int(row["f_waiting"]),
            "sent": int(row["f_sent"]),
            "unplanned": int(row["f_unplanned"]),
            "ready": int(row["f_ready"]),
            "next_at": _iso(row["f_next"]),
            "earliest": _iso(row["f_earliest"]),
        },
        "reminder": {
            "waiting": int(row["r_waiting"]),
            "sent": int(row["r_sent"]),
            "unplanned": int(row["r_unplanned"]),
            "ready": int(row["r_ready"]),
            "next_at": _iso(row["r_next"]),
            "earliest": _iso(reminder_basis + REMINDER_GAP) if reminder_basis is not None else None,
        },
    }


def list_rounds(conn, company_id) -> list[dict[str, Any]]:
    """Every wave for this company. Counts and dates only: no addresses."""
    rows = conn.execute(
        """
        SELECT
          r.label,
          r.opened_on,
          r.closed_on,
          count(i.id) FILTER (WHERE i.status = 'pending') AS waiting,
          count(i.id) FILTER (WHERE i.status = 'submitted') AS responded,
          (
            SELECT max(h.submitted_on)
            FROM hse_responses AS h
            WHERE h.round_id = r.id
          ) AS latest_response_on,
          (
            SELECT count(*)
            FROM hse_declines AS d
            WHERE d.round_id = r.id
          ) AS declined
        FROM company_rounds AS r
        LEFT JOIN invitations AS i ON i.round_id = r.id
        WHERE r.company_id = %s
        GROUP BY r.id
        ORDER BY r.opened_on DESC, r.created_at DESC
        """,
        (company_id,),
    ).fetchall()
    listed = []
    for row in rows:
        waiting = int(row["waiting"])
        responded = int(row["responded"])
        invited = waiting + responded
        responded_percent = _percent(responded, invited)
        listed.append(
            {
                "label": row["label"],
                "opened_on": _day(row["opened_on"]),
                "closed_on": _day(row["closed_on"]),
                "invited": invited,
                "responded_percent": responded_percent,
                "waiting_percent": None if responded_percent is None else 100 - responded_percent,
                "latest_response_on": _day(row["latest_response_on"]),
                "declined": int(row["declined"]),
            }
        )
    return listed


def submit_invitation(
    conn,
    token: str,
    *,
    submitted_on: date,
    demographics: dict[str, Any],
    answers: list[int],
) -> UUID:
    """Save one anonymous form for the invitation's company and mark that link used.

    The token is only the lookup key. It is not written on the answer.
    """
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    invitation = conn.execute(
        """
        SELECT id, company_id, round_id, status, section
        FROM invitations
        WHERE link_token_hash = %s
        FOR UPDATE
        """,
        (digest,),
    ).fetchone()
    if invitation is None:
        raise UnknownInvitation()
    if invitation["status"] != "pending":
        raise InvitationAlreadySubmitted()
    response_id = record_response(
        conn,
        company_id=invitation["company_id"],
        round_id=invitation["round_id"],
        submitted_on=submitted_on,
        demographics=demographics,
        answers=answers,
        section=invitation["section"],
    )
    conn.execute("DELETE FROM hse_drafts WHERE link_token_hash = %s", (digest,))
    updated = conn.execute(
        """
        UPDATE invitations
        SET status = 'submitted', submitted_at = now()
        WHERE id = %s
          AND status = 'pending'
        """,
        (invitation["id"],),
    )
    if updated.rowcount != 1:
        raise InvitationAlreadySubmitted()
    return response_id


def decline_invitation(conn, token: str, *, declined_on: date) -> None:
    """The person chose not to take part. The link counts as used, and the choice is counted anonymously.

    For completeness this is like an answer: the invitation is marked submitted and any
    unfinished draft is dropped. The count goes in hse_declines, which has no invitation
    id, address, or token, only the round, the day, and the section the link carried.
    """
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    invitation = conn.execute(
        """
        SELECT id, company_id, round_id, status, section
        FROM invitations
        WHERE link_token_hash = %s
        FOR UPDATE
        """,
        (digest,),
    ).fetchone()
    if invitation is None:
        raise UnknownInvitation()
    if invitation["status"] != "pending":
        raise InvitationAlreadySubmitted()
    conn.execute(
        """
        INSERT INTO hse_declines (id, company_id, round_id, declined_on, section)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (uuid4(), invitation["company_id"], invitation["round_id"], declined_on, invitation["section"]),
    )
    conn.execute("DELETE FROM hse_drafts WHERE link_token_hash = %s", (digest,))
    updated = conn.execute(
        """
        UPDATE invitations
        SET status = 'submitted', submitted_at = now()
        WHERE id = %s
          AND status = 'pending'
        """,
        (invitation["id"],),
    )
    if updated.rowcount != 1:
        raise InvitationAlreadySubmitted()


def record_response(
    conn,
    *,
    company_id,
    round_id,
    submitted_on: date,
    demographics: dict[str, Any],
    answers: list[int],
    section: str | None = None,
) -> UUID:
    """Insert one anonymous form. No email, token, invitation id, or address.

    section is the group label the invitation already carried. The person never sends it.
    """
    if len(answers) != 35 or any(type(value) is not int or not 1 <= value <= 5 for value in answers):
        raise ValueError("HSE answers must be 35 integers from 1 to 5")
    cleaned = clean_demographics(demographics)
    response_id = uuid4()
    columns = ", ".join(ITEM_COLUMNS)
    placeholders = ", ".join(["%s"] * 35)
    demo_columns = ", ".join(DEMOGRAPHIC_COLUMNS)
    demo_placeholders = ", ".join(["%s"] * len(DEMOGRAPHIC_COLUMNS))
    demo_values = [cleaned.get(column) for column in DEMOGRAPHIC_COLUMNS]
    conn.execute(
        f"""
        INSERT INTO hse_responses (
            id, company_id, round_id, submitted_on, section, demographics, {demo_columns}, {columns}
        )
        VALUES (%s, %s, %s, %s, %s, %s, {demo_placeholders}, {placeholders})
        """,
        (response_id, company_id, round_id, submitted_on, section, Json(cleaned), *demo_values, *answers),
    )
    return response_id


def clean_demographics(raw: dict[str, Any], *, require_complete: bool = True) -> dict[str, Any]:
    """Keep Anexo B codes only. The form no longer asks them, so a new answer may omit every one."""
    if not isinstance(raw, dict):
        raise DemographicRejected("demographics must be an object")
    cleaned: dict[str, Any] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or not key.strip():
            raise DemographicRejected("invalid demographic key")
        norm = key.strip().casefold()
        if norm in BLOCKED_DEMOGRAPHIC_KEYS:
            raise DemographicRejected(norm)
        allowed = DEMOGRAPHIC_FIELDS.get(norm)
        if allowed is None:
            raise DemographicRejected("unknown demographic key")
        if isinstance(value, bool) or not isinstance(value, str):
            raise DemographicRejected("invalid demographic value")
        norm_value = value.strip().casefold()
        if norm_value not in allowed:
            raise DemographicRejected("invalid demographic value")
        cleaned[norm] = norm_value
    if require_complete:
        missing = REQUIRED_DEMOGRAPHIC_KEYS - cleaned.keys()
        if missing:
            raise DemographicRejected("required demographic")
    return cleaned


def clean_draft_answers(raw: list[Any]) -> list[int | None]:
    """Thirty-five marks. An unanswered item is None."""
    if not isinstance(raw, list) or len(raw) != 35:
        raise ValueError("draft answers must be 35 marks")
    cleaned: list[int | None] = []
    for value in raw:
        if value is None:
            cleaned.append(None)
            continue
        if type(value) is not int or not 1 <= value <= 5:
            raise ValueError("draft answers must be 35 marks")
        cleaned.append(value)
    return cleaned


def save_draft(
    conn,
    token: str,
    *,
    place: str,
    item_index: int,
    demographics: dict[str, Any],
    answers: list[Any],
) -> None:
    """Store an unfinished form for this link. The invitation stays pending.

    The row is keyed by the token hash, which also sits on the invitation.
    Submit deletes it. The hash is not written on the finished answer.
    """
    if place not in {"profile", "ask"}:
        raise ValueError("draft place")
    if type(item_index) is not int or isinstance(item_index, bool) or not 0 <= item_index <= 34:
        raise ValueError("draft index")
    if place == "profile":
        item_index = 0
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    invitation = conn.execute(
        """
        SELECT id, status
        FROM invitations
        WHERE link_token_hash = %s
        FOR UPDATE
        """,
        (digest,),
    ).fetchone()
    if invitation is None:
        raise UnknownInvitation()
    if invitation["status"] != "pending":
        raise InvitationAlreadySubmitted()
    cleaned = clean_demographics(demographics, require_complete=False)
    marks = clean_draft_answers(answers)
    columns = ["link_token_hash", "place", "item_index", "demographics", *DEMOGRAPHIC_COLUMNS, *ITEM_COLUMNS]
    values: list[Any] = [digest, place, item_index, Json(cleaned), *[cleaned.get(column) for column in DEMOGRAPHIC_COLUMNS], *marks]
    assignments = ", ".join(f"{column} = EXCLUDED.{column}" for column in columns if column != "link_token_hash")
    placeholders = ", ".join(["%s"] * len(values))
    conn.execute(
        f"""
        INSERT INTO hse_drafts ({", ".join(columns)}, updated_at)
        VALUES ({placeholders}, now())
        ON CONFLICT (link_token_hash) DO UPDATE SET
            {assignments},
            updated_at = now()
        """,
        values,
    )


def open_pending_invitation(conn, token: str) -> dict[str, Any]:
    """Return the company name and any unfinished form for a pending link.

    draft is None when the link is valid and nothing has been saved yet.
    The company name is the same for every person in that wave.
    Does not return the address, the token, or the invitation id.
    """
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    mark_columns = ", ".join(f"d.{column}" for column in ITEM_COLUMNS)
    row = conn.execute(
        f"""
        SELECT c.name AS company_name, i.status, d.place, d.item_index, d.demographics, {mark_columns}
        FROM invitations AS i
        JOIN companies AS c ON c.id = i.company_id
        LEFT JOIN hse_drafts AS d ON d.link_token_hash = i.link_token_hash
        WHERE i.link_token_hash = %s
        """,
        (digest,),
    ).fetchone()
    if row is None:
        raise UnknownInvitation()
    if row["status"] != "pending":
        raise InvitationAlreadySubmitted()
    draft = None
    if row["place"] is not None:
        draft = {
            "place": row["place"],
            "index": row["item_index"],
            "demographics": row["demographics"] or {},
            "answers": [row[column] for column in ITEM_COLUMNS],
        }
    return {"company_name": row["company_name"], "draft": draft}


def _day(value) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _percent(part: int, whole: int) -> int | None:
    if whole <= 0:
        return None
    return round(100 * part / whole)


def _open_round(conn, company_id) -> tuple[Any, Any, str]:
    row = conn.execute(
        """
        SELECT c.id AS company_id, r.id AS round_id, r.label
        FROM companies AS c
        JOIN company_rounds AS r ON r.company_id = c.id
        WHERE c.id = %s
          AND r.closed_on IS NULL
        """,
        (company_id,),
    ).fetchone()
    if row is None:
        raise NoOpenRound()
    return row["company_id"], row["round_id"], row["label"]


def _source_name(filename: str) -> str:
    name = Path(filename or "upload").name
    cleaned = "".join(ch for ch in name if ch.isprintable()).strip()
    return (cleaned or "upload")[:180]
