"""Company portal. Each login is one company. Lists and answers stay inside it.

Statistics are that company's own round. Invitation lists are stored in PostgreSQL.
"""

from __future__ import annotations

import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Header, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import StringConstraints

from app.db.session import DatabaseUnavailable, connect, ensure_schema
from app.models.schemas import (
    AccountAck,
    AccountEmail,
    AccountToken,
    ChargeMethodChoice,
    CompanyAccountRow,
    CompanyLogin,
    CompanyLoginResponse,
    CompanyOverview,
    CompanyRoundRow,
    FormQuote,
    RoundClosed,
    InvitationRetryResult,
    ListQuote,
    InvitationRoster,
    InvitationUploadResult,
    PasswordReset,
    SendFormsRequest,
    SendFormsResult,
    StepCancel,
    StepCancelResult,
    StepRequest,
    StepResult,
)
from app.services.campaign_store import (
    BadSchedule,
    ChargeNotFound,
    NoOpenRound,
    NothingToSend,
    PaymentNotReady,
    RoundHasUnsent,
    StepBlocked,
    VideoNotConfigured,
    add_invitations,
    cancel_step,
    close_round_and_open_next,
    choose_form_charge,
    list_invitations,
    plan_step,
    preview_invitations,
    list_rounds,
    process_due,
    release_invitations,
    require_paid,
    retry_unsent,
)
from app.services.form_pricing import (
    SkipNotAllowed,
    UnknownPaymentMethod,
    gate_payment,
)
from app.services.account_mail import send_confirmation, send_reset
from app.services.company_accounts import (
    CompanySession,
    EmailUnconfirmed,
    apply_password_reset,
    authenticate,
    begin_password_reset,
    confirm_access,
    issue_passage,
    list_company_accounts,
    reissue_confirmation,
    session_from_passage,
)
from app.services.company_overview import UnknownSection, overview_for_round
from app.services.results_export import UnknownRound, export_results
from app.services.invitation_file import InvitationFileError, parse_invitation_file
from app.services.invitation_mail import MailDeliveryError, MailNotConfigured
from app.services.invitation_video import video_file
from app.services.invitation_whatsapp import (
    ChannelsNotConfigured,
    WhatsAppDeliveryError,
    WhatsAppNotConfigured,
)

log = logging.getLogger(__name__)

router = APIRouter(prefix="/company", tags=["company"])

TOKEN_HEADER = "X-Company-Token"


def require_company_token(
    x_company_token: Annotated[str | None, Header(alias=TOKEN_HEADER)] = None,
) -> CompanySession:
    provided = (x_company_token or "").strip()
    if not provided:
        raise HTTPException(status_code=401, detail="Invalid company session")
    try:
        with connect() as conn:
            ensure_schema(conn)
            session = session_from_passage(conn, provided)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    if session is None:
        raise HTTPException(status_code=401, detail="Invalid company session")
    return session


def require_internal(session: CompanySession = Depends(require_company_token)) -> CompanySession:
    """The internal account places lists and sends them for other companies."""
    if session.slug != "internal":
        raise HTTPException(status_code=403, detail={"code": "not_admin"})
    return session


def _company_by_slug(conn, slug: str) -> tuple:
    row = conn.execute(
        "SELECT id, slug FROM companies WHERE slug = %s",
        (slug,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail={"code": "company_not_found"})
    return row["id"], row["slug"]


@router.post("/login", response_model=CompanyLoginResponse)
def company_login(body: CompanyLogin) -> CompanyLoginResponse:
    try:
        with connect() as conn:
            ensure_schema(conn)
            session = authenticate(conn, body.username, body.password)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    except EmailUnconfirmed as exc:
        raise HTTPException(status_code=403, detail={"code": "email_unconfirmed"}) from exc
    if session is None:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return CompanyLoginResponse(
        success=True,
        passage=issue_passage(session),
        company_slug=session.slug,
        company_name=session.name,
    )


@router.post("/confirm", response_model=AccountAck)
def confirm_company_email(body: AccountToken) -> AccountAck:
    """Open the account named by the confirmation link. The link is single use."""
    try:
        with connect() as conn:
            ensure_schema(conn)
            opened = confirm_access(conn, body.token)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    if not opened:
        raise HTTPException(status_code=400, detail={"code": "invalid_token"})
    return AccountAck()


@router.post("/confirm/resend", response_model=AccountAck)
def resend_company_confirmation(body: AccountEmail) -> AccountAck:
    """Send another confirmation when the account is still closed. A missing email stays quiet."""
    try:
        with connect() as conn:
            ensure_schema(conn)
            pending = reissue_confirmation(conn, body.email)
            if pending is not None:
                send_confirmation(*pending)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    except MailNotConfigured as exc:
        raise HTTPException(status_code=503, detail={"code": "mail_not_configured"}) from exc
    except MailDeliveryError as exc:
        raise HTTPException(status_code=503, detail={"code": "mail_failed"}) from exc
    return AccountAck()


@router.post("/password/forgot", response_model=AccountAck)
def forgot_company_password(body: AccountEmail) -> AccountAck:
    """Send a reset link to a confirmed email. An unknown address gets the same answer."""
    try:
        with connect() as conn:
            ensure_schema(conn)
            pending = begin_password_reset(conn, body.email)
            if pending is not None:
                send_reset(*pending)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    except MailNotConfigured as exc:
        raise HTTPException(status_code=503, detail={"code": "mail_not_configured"}) from exc
    except MailDeliveryError as exc:
        raise HTTPException(status_code=503, detail={"code": "mail_failed"}) from exc
    return AccountAck()


@router.post("/password/reset", response_model=AccountAck)
def reset_company_password(body: PasswordReset) -> AccountAck:
    """Store a new password when the reset link is still valid."""
    try:
        with connect() as conn:
            ensure_schema(conn)
            changed = apply_password_reset(conn, body.token, body.password)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    if not changed:
        raise HTTPException(status_code=400, detail={"code": "invalid_token"})
    return AccountAck()


@router.get("/overview", response_model=CompanyOverview)
def company_overview(
    round_label: Annotated[str, Query(alias="round", min_length=1, max_length=120)],
    section: Annotated[
        list[Annotated[str, StringConstraints(min_length=1, max_length=60)]] | None,
        Query(max_length=200),
    ] = None,
    session: CompanySession = Depends(require_company_token),
) -> CompanyOverview:
    """Aggregate for one round of the signed-in company. Another company's round is absent.

    With `section`, the same figures for that section only. Repeat it
    (`section=A&section=B`) to pool several sections into one group. A name the round
    does not have is 404 `unknown_section`.
    """
    try:
        with connect() as conn:
            ensure_schema(conn)
            overview = overview_for_round(
                conn,
                session.company_id,
                session.slug,
                round_label.strip(),
                section=section,
            )
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    except UnknownSection as exc:
        raise HTTPException(status_code=404, detail={"code": "unknown_section"}) from exc
    if overview is None:
        raise HTTPException(status_code=404, detail={"code": "unknown_round"})
    return CompanyOverview.model_validate(overview)


XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _results_download(
    company_id,
    slug: str,
    name: str,
    round_label: str | None,
    lang: str,
) -> Response:
    """The group figures of one round, or of every round, as an Excel file.

    Aggregate only: the workbook has no address, token, or single answer.
    """
    try:
        with connect() as conn:
            ensure_schema(conn)
            data, filename = export_results(
                conn,
                company_id,
                slug,
                name,
                round_label.strip() if round_label is not None else None,
                lang,
            )
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    except UnknownRound as exc:
        raise HTTPException(status_code=404, detail={"code": "unknown_round"}) from exc
    return Response(
        content=data,
        media_type=XLSX_TYPE,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/results/export")
def export_company_results(
    round_label: Annotated[str | None, Query(alias="round", min_length=1, max_length=120)] = None,
    lang: Annotated[str, Query(pattern="^(pt-BR|en)$")] = "pt-BR",
    session: CompanySession = Depends(require_company_token),
) -> Response:
    """Download the signed-in company's results. Without `round`, every round in one file.

    A label the company does not have is 404 `unknown_round`, another company's included.
    """
    return _results_download(session.company_id, session.slug, session.name, round_label, lang)


@router.get("/invitations", response_model=InvitationRoster)
def company_invitations(session: CompanySession = Depends(require_company_token)) -> InvitationRoster:
    try:
        with connect() as conn:
            ensure_schema(conn)
            roster = list_invitations(conn, session.company_id)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    except NoOpenRound as exc:
        raise HTTPException(status_code=409, detail={"code": "no_open_round"}) from exc
    return InvitationRoster.model_validate(roster)


@router.get("/rounds", response_model=list[CompanyRoundRow])
def company_rounds(session: CompanySession = Depends(require_company_token)) -> list[CompanyRoundRow]:
    try:
        with connect() as conn:
            ensure_schema(conn)
            rows = list_rounds(conn, session.company_id)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    return [CompanyRoundRow.model_validate(row) for row in rows]


def _close_round(company_id) -> RoundClosed:
    try:
        with connect() as conn:
            ensure_schema(conn)
            done = close_round_and_open_next(conn, company_id)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    except NoOpenRound as exc:
        raise HTTPException(status_code=409, detail={"code": "no_open_round"}) from exc
    except RoundHasUnsent as exc:
        raise HTTPException(status_code=409, detail={"code": "unsent_invitations", "count": exc.count}) from exc
    return RoundClosed.model_validate(done)


@router.post("/rounds/close", response_model=RoundClosed)
def close_own_round(session: CompanySession = Depends(require_internal)) -> RoundClosed:
    """Close the admin's own open round and start the next one."""
    return _close_round(session.company_id)


@router.post("/accounts/{slug}/rounds/close", response_model=RoundClosed)
def close_account_round(slug: str, _session: CompanySession = Depends(require_internal)) -> RoundClosed:
    """Close that company's open round and start the next one. Only the internal login can."""
    try:
        with connect() as conn:
            ensure_schema(conn)
            company_id, _slug = _company_by_slug(conn, slug)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    return _close_round(company_id)


def _parsed_upload(file: UploadFile):
    data = file.file.read(1_000_001)
    if len(data) > 1_000_000:
        raise HTTPException(status_code=400, detail={"code": "bad_file"})
    try:
        return parse_invitation_file(file.filename or "", data)
    except InvitationFileError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": exc.code, "columns": exc.columns},
        ) from exc


def _quote_for(company_id, file: UploadFile) -> ListQuote:
    """Price the file. The addresses stay unstored and no message goes out."""
    parsed = _parsed_upload(file)
    try:
        with connect() as conn:
            ensure_schema(conn)
            preview = preview_invitations(conn, company_id, parsed)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    except NoOpenRound as exc:
        raise HTTPException(status_code=409, detail={"code": "no_open_round"}) from exc
    return ListQuote.model_validate(preview)


def _upload_for(
    company_id,
    slug: str,
    file: UploadFile,
    method: str,
    skip: str,
    *,
    allow_skip: bool = False,
) -> InvitationUploadResult:
    """Store the list on this company.

    A company skips only when its own slug is internal. The internal login may
    skip for another company, which is ``allow_skip``.
    """
    parsed = _parsed_upload(file)
    release = skip.strip().lower() in {"1", "true", "yes"}
    if release and slug != "internal" and not allow_skip:
        raise HTTPException(status_code=403, detail={"code": "skip_not_allowed"})
    try:
        with connect() as conn:
            ensure_schema(conn)
            preview = preview_invitations(conn, company_id, parsed)
            try:
                chosen = gate_payment(slug, method, release, preview["forms"], allow_skip=allow_skip)
            except SkipNotAllowed as exc:
                raise HTTPException(status_code=403, detail={"code": "skip_not_allowed"}) from exc
            except UnknownPaymentMethod as exc:
                raise HTTPException(status_code=422, detail={"code": "unknown_method"}) from exc
            stored = add_invitations(
                conn,
                company_id,
                file.filename or "",
                parsed,
                method=chosen,
                skipped=release,
            )
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    except NoOpenRound as exc:
        raise HTTPException(status_code=409, detail={"code": "no_open_round"}) from exc
    except MailNotConfigured as exc:
        raise HTTPException(status_code=503, detail={"code": "mail_not_configured"}) from exc
    except WhatsAppNotConfigured as exc:
        raise HTTPException(status_code=503, detail={"code": "whatsapp_not_configured"}) from exc
    except ChannelsNotConfigured as exc:
        raise HTTPException(status_code=503, detail={"code": "channels_not_configured"}) from exc
    except MailDeliveryError as exc:
        raise HTTPException(status_code=502, detail={"code": "mail_failed"}) from exc
    except WhatsAppDeliveryError as exc:
        raise HTTPException(status_code=502, detail={"code": "whatsapp_failed"}) from exc
    return InvitationUploadResult.model_validate(stored)


def _send_for(
    company_id,
    body: SendFormsRequest,
    background: BackgroundTasks,
    admin: bool = False,
) -> SendFormsResult:
    """Choose when this company's saved addresses get the video and the form.

    Only an admin route may ask for form_now: the form alone, right away, with no video.
    """
    if body.mode == "form_now" and not admin:
        raise HTTPException(status_code=403, detail={"code": "admin_only"})
    if body.mode == "schedule":
        for value in (body.video_at, body.form_at):
            if value is None or value.tzinfo is None:
                raise HTTPException(status_code=422, detail={"code": "bad_schedule"})
    try:
        with connect() as conn:
            ensure_schema(conn)
            if not admin:
                require_paid(conn, company_id)
            if body.mode == "now":
                result = release_invitations(conn, company_id)
            elif body.mode == "form_now":
                result = release_invitations(conn, company_id, with_video=False)
            else:
                result = release_invitations(conn, company_id, body.video_at, body.form_at)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    except NoOpenRound as exc:
        raise HTTPException(status_code=409, detail={"code": "no_open_round"}) from exc
    except PaymentNotReady as exc:
        raise HTTPException(status_code=409, detail={"code": "payment_pending"}) from exc
    except NothingToSend as exc:
        raise HTTPException(status_code=409, detail={"code": "nothing_to_send"}) from exc
    except BadSchedule as exc:
        raise HTTPException(status_code=422, detail={"code": exc.code}) from exc
    except VideoNotConfigured as exc:
        raise HTTPException(status_code=503, detail={"code": "video_not_configured"}) from exc
    except MailNotConfigured as exc:
        raise HTTPException(status_code=503, detail={"code": "mail_not_configured"}) from exc
    except WhatsAppNotConfigured as exc:
        raise HTTPException(status_code=503, detail={"code": "whatsapp_not_configured"}) from exc
    except ChannelsNotConfigured as exc:
        raise HTTPException(status_code=503, detail={"code": "channels_not_configured"}) from exc
    if result["immediate"]:
        background.add_task(_send_due_now, company_id)
    return SendFormsResult.model_validate(result)


@router.get("/accounts", response_model=list[CompanyAccountRow])
def company_account_list(_session: CompanySession = Depends(require_internal)) -> list[CompanyAccountRow]:
    """Companies the internal account can place a list for. Other logins cannot read this."""
    try:
        with connect() as conn:
            ensure_schema(conn)
            rows = list_company_accounts(conn)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    return [CompanyAccountRow.model_validate(row) for row in rows]


@router.get("/accounts/{slug}/results/export")
def export_account_results(
    slug: str,
    round_label: Annotated[str | None, Query(alias="round", min_length=1, max_length=120)] = None,
    lang: Annotated[str, Query(pattern="^(pt-BR|en)$")] = "pt-BR",
    _session: CompanySession = Depends(require_internal),
) -> Response:
    """The internal account downloads the results of any company, in the same shape."""
    try:
        with connect() as conn:
            ensure_schema(conn)
            row = conn.execute("SELECT id, slug, name FROM companies WHERE slug = %s", (slug,)).fetchone()
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    if row is None:
        raise HTTPException(status_code=404, detail={"code": "company_not_found"})
    return _results_download(row["id"], row["slug"], row["name"], round_label, lang)


@router.post("/accounts/{slug}/invitations/quote", response_model=ListQuote)
def quote_account_invitations(
    slug: str,
    file: UploadFile = File(...),
    _session: CompanySession = Depends(require_internal),
) -> ListQuote:
    """Price a file for another company. Nothing is stored on the internal account."""
    try:
        with connect() as conn:
            ensure_schema(conn)
            company_id, _slug = _company_by_slug(conn, slug)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    return _quote_for(company_id, file)


@router.post("/accounts/{slug}/invitations", response_model=InvitationUploadResult)
def upload_account_invitations(
    slug: str,
    file: UploadFile = File(...),
    method: Annotated[str, Form()] = "",
    skip: Annotated[str, Form()] = "",
    _session: CompanySession = Depends(require_internal),
) -> InvitationUploadResult:
    """Place the list on that company. An admin placement is never a charge.

    method and skip are accepted and ignored, so this route cannot record a charge.
    """
    del method, skip
    try:
        with connect() as conn:
            ensure_schema(conn)
            company_id, target_slug = _company_by_slug(conn, slug)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    return _upload_for(company_id, target_slug, file, "", "1", allow_skip=True)


@router.post("/accounts/{slug}/invitations/send", response_model=SendFormsResult)
def send_account_invitations(
    slug: str,
    body: SendFormsRequest,
    background: BackgroundTasks,
    _session: CompanySession = Depends(require_internal),
) -> SendFormsResult:
    """Send the video and the form for addresses held on that company.

    The body may also be {"mode": "form_now"}: the form alone, immediately, with no video.
    """
    try:
        with connect() as conn:
            ensure_schema(conn)
            company_id, _slug = _company_by_slug(conn, slug)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    return _send_for(company_id, body, background, admin=True)


@router.post("/invitations/quote", response_model=ListQuote)
def quote_company_invitations(
    file: UploadFile = File(...),
    session: CompanySession = Depends(require_company_token),
) -> ListQuote:
    return _quote_for(session.company_id, file)


@router.post("/invitations", response_model=InvitationUploadResult)
def upload_company_invitations(
    file: UploadFile = File(...),
    method: Annotated[str, Form()] = "",
    skip: Annotated[str, Form()] = "",
    session: CompanySession = Depends(require_company_token),
) -> InvitationUploadResult:
    return _upload_for(session.company_id, session.slug, file, method, skip)


@router.post("/charges/{charge_id}", response_model=FormQuote)
def choose_company_charge(
    charge_id: str,
    payload: ChargeMethodChoice,
    session: CompanySession = Depends(require_company_token),
) -> FormQuote:
    """Store the chosen method for this list. Does not debit."""
    try:
        UUID(charge_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail={"code": "charge_not_found"}) from exc
    try:
        with connect() as conn:
            ensure_schema(conn)
            quote = choose_form_charge(conn, session.company_id, charge_id, payload.method)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    except UnknownPaymentMethod as exc:
        raise HTTPException(status_code=422, detail={"code": "unknown_method"}) from exc
    except ChargeNotFound as exc:
        raise HTTPException(status_code=404, detail={"code": "charge_not_found"}) from exc
    return FormQuote.model_validate(quote)


@router.post("/invitations/send", response_model=SendFormsResult)
def send_company_invitations(
    body: SendFormsRequest,
    background: BackgroundTasks,
    session: CompanySession = Depends(require_company_token),
) -> SendFormsResult:
    """Choose when the saved addresses get the video and the form. Nothing leaves in this call.

    The server sends each message when its time comes. "now" makes both due at once, and the
    form follows the video by about a minute.
    """
    return _send_for(session.company_id, body, background)


def _send_due_now(company_id) -> None:
    """Start the send right after the response, without waiting for the next minute."""
    try:
        with connect() as conn:
            ensure_schema(conn)
            process_due(conn, company_id=company_id)
    except Exception as exc:  # the scheduler tries again on its next pass
        log.warning("immediate send did not run: %s", type(exc).__name__)


def _step_error(exc: Exception) -> HTTPException:
    """The same codes for planning and cancelling a step."""
    if isinstance(exc, DatabaseUnavailable):
        return HTTPException(status_code=503, detail={"code": "database_unavailable"})
    if isinstance(exc, NoOpenRound):
        return HTTPException(status_code=409, detail={"code": "no_open_round"})
    if isinstance(exc, PaymentNotReady):
        return HTTPException(status_code=409, detail={"code": "payment_pending"})
    if isinstance(exc, NothingToSend):
        return HTTPException(status_code=409, detail={"code": "nothing_to_send"})
    if isinstance(exc, StepBlocked):
        return HTTPException(status_code=409, detail={"code": exc.code})
    if isinstance(exc, BadSchedule):
        detail: dict = {"code": exc.code}
        if exc.earliest is not None:
            detail["earliest"] = exc.earliest.isoformat()
        return HTTPException(status_code=422, detail=detail)
    if isinstance(exc, VideoNotConfigured):
        return HTTPException(status_code=503, detail={"code": "video_not_configured"})
    if isinstance(exc, MailNotConfigured):
        return HTTPException(status_code=503, detail={"code": "mail_not_configured"})
    if isinstance(exc, WhatsAppNotConfigured):
        return HTTPException(status_code=503, detail={"code": "whatsapp_not_configured"})
    if isinstance(exc, ChannelsNotConfigured):
        return HTTPException(status_code=503, detail={"code": "channels_not_configured"})
    raise exc


_STEP_ERRORS = (
    DatabaseUnavailable,
    NoOpenRound,
    PaymentNotReady,
    NothingToSend,
    StepBlocked,
    BadSchedule,
    VideoNotConfigured,
    MailNotConfigured,
    WhatsAppNotConfigured,
    ChannelsNotConfigured,
)


@router.post("/invitations/step", response_model=StepResult)
def plan_company_step(
    body: StepRequest,
    background: BackgroundTasks,
    session: CompanySession = Depends(require_company_token),
) -> StepResult:
    """Choose when one step goes out: the video, the form, or the reminder. Nothing leaves in this call.

    Each step is its own call. The form needs the video planned first and never goes earlier than
    it. The reminder needs the form planned and waits two days after it. None of them go out
    while a list of the round is unpaid. The server sends each message when its time comes.
    """
    if body.mode == "schedule" and (body.at is None or body.at.tzinfo is None):
        raise HTTPException(status_code=422, detail={"code": "bad_schedule"})
    try:
        with connect() as conn:
            ensure_schema(conn)
            result = plan_step(conn, session.company_id, body.step, body.at if body.mode == "schedule" else None)
    except _STEP_ERRORS as exc:
        raise _step_error(exc) from exc
    if result["immediate"]:
        background.add_task(_send_due_now, session.company_id)
    return StepResult.model_validate(result)


@router.post("/invitations/step/cancel", response_model=StepCancelResult)
def cancel_company_step(
    body: StepCancel,
    session: CompanySession = Depends(require_company_token),
) -> StepCancelResult:
    """Take back a step planned for later. One that is already on its way cannot be taken back."""
    try:
        with connect() as conn:
            ensure_schema(conn)
            result = cancel_step(conn, session.company_id, body.step)
    except _STEP_ERRORS as exc:
        raise _step_error(exc) from exc
    return StepCancelResult.model_validate(result)


@router.get("/tutorial-video")
def company_tutorial_video(_session: CompanySession = Depends(require_company_token)) -> FileResponse:
    """The same tutorial video the participants get, so the company can watch what they will see."""
    path = video_file()
    if path is None:
        raise HTTPException(status_code=404, detail={"code": "video_not_configured"})
    return FileResponse(
        path,
        media_type="video/mp4",
        headers={"Cache-Control": "private, max-age=3600", "X-Robots-Tag": "noindex"},
    )


@router.post("/invitations/retry", response_model=InvitationRetryResult)
def retry_company_invitations(
    session: CompanySession = Depends(require_company_token),
) -> InvitationRetryResult:
    """Send the stored link again for addresses in this round whose message never left."""
    try:
        with connect() as conn:
            ensure_schema(conn)
            result = retry_unsent(conn, session.company_id)
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    except NoOpenRound as exc:
        raise HTTPException(status_code=409, detail={"code": "no_open_round"}) from exc
    except MailNotConfigured as exc:
        raise HTTPException(status_code=503, detail={"code": "mail_not_configured"}) from exc
    except WhatsAppNotConfigured as exc:
        raise HTTPException(status_code=503, detail={"code": "whatsapp_not_configured"}) from exc
    except ChannelsNotConfigured as exc:
        raise HTTPException(status_code=503, detail={"code": "channels_not_configured"}) from exc
    return InvitationRetryResult.model_validate(result)
