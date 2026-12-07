"""The three steps of a round, each planned on its own: the video, the form, and the reminder."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.db.session import connect
from app.main import app
from app.models.schemas import InvitationRoster, StepRequest
from app.services import invitation_whatsapp as wa
from app.services.campaign_store import (
    REMINDER_GAP,
    BadSchedule,
    NothingToSend,
    StepBlocked,
    cancel_step,
    list_invitations,
    plan_step,
    process_due,
)
from app.services.invitation_mail import build_invitation_message


@pytest.fixture(autouse=True)
def _video_is_on_the_server(monkeypatch):
    monkeypatch.setattr("app.services.campaign_store.video_ready", lambda settings=None: True)


class Outbox:
    """Records what the fake channels were asked to send, in order."""

    def __init__(self) -> None:
        self.events: list[tuple[str, str]] = []

    def mail(self, pairs, kind="form"):
        for address, _token in pairs:
            self.events.append((kind, address))
        return list(pairs), []

    def of(self, kind: str) -> list[str]:
        return [address for event_kind, address in self.events if event_kind == kind]


@pytest.fixture
def outbox(monkeypatch):
    box = Outbox()
    monkeypatch.setattr("app.services.campaign_store.smtp_ready", lambda settings=None: True)
    monkeypatch.setattr("app.services.campaign_store.deliver_invitations", box.mail)
    return box


def _session(login: str, password: str):
    client = TestClient(app)
    logged = client.post("/api/v1/company/login", json={"username": login, "password": password})
    assert logged.status_code == 200, logged.text
    headers = {"X-Company-Token": logged.json()["passage"]}
    slug = logged.json()["company_slug"]
    with connect() as conn:
        company = conn.execute("SELECT id FROM companies WHERE slug = %s", (slug,)).fetchone()["id"]
        before = {
            table: {row["id"] for row in conn.execute(f"SELECT id FROM {table}").fetchall()}
            for table in ("invitations", "invitation_uploads")
        }
    return client, headers, company, before


def _forget(before: dict) -> None:
    with connect() as conn:
        for table in ("invitations", "invitation_uploads"):
            now = {row["id"] for row in conn.execute(f"SELECT id FROM {table}").fetchall()}
            new = list(now - before[table])
            if not new:
                continue
            if table == "invitations":
                conn.execute("DELETE FROM invitations WHERE id = ANY(%s)", (new,))
            else:
                conn.execute("DELETE FROM form_charges WHERE upload_id = ANY(%s)", (new,))
                conn.execute("DELETE FROM invitation_uploads WHERE id = ANY(%s)", (new,))
        conn.commit()


@pytest.fixture
def internal(postgres):
    """The internal login: its own lists are released without a charge, so they count as paid."""
    client, headers, company, before = _session("admin", "admintest")
    yield client, headers, company
    _forget(before)


@pytest.fixture
def customer(postgres):
    """A company login that is not internal: a saved list is unpaid until a charge is marked paid."""
    client, headers, company, before = _session("artigo", "voltarassamambanhas")
    yield client, headers, company
    _forget(before)


def _save(client, headers, email: str, skip: bool) -> None:
    saved = client.post(
        "/api/v1/company/invitations",
        headers=headers,
        data={"skip": "1" if skip else ""},
        files={"file": ("pytest.csv", f"email\n{email}\n".encode(), "text/csv")},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["accepted"] == 1


def _row(email: str) -> dict:
    with connect() as conn:
        return conn.execute(
            """
            SELECT video_due_at, video_sent_at, form_due_at, sent_at, reminder_due_at, reminder_sent_at
            FROM invitations WHERE email = %s
            """,
            (email,),
        ).fetchone()


def _steps(company) -> dict:
    with connect() as conn:
        return list_invitations(conn, company)["steps"]


def test_a_saved_list_has_no_step_planned_and_the_video_comes_first(internal, outbox):
    client, headers, company = internal
    email = f"pytest-{uuid4().hex}@example.com"
    _save(client, headers, email, skip=True)
    row = _row(email)
    assert all(row[column] is None for column in row)
    steps = _steps(company)
    assert steps["video"]["ready"] >= 1 and steps["video"]["waiting"] == 0
    assert steps["form"]["ready"] == 0 and steps["form"]["unplanned"] >= 1
    assert steps["reminder"]["ready"] == 0
    with connect() as conn:
        with pytest.raises(StepBlocked) as blocked:
            plan_step(conn, company, "form")
        assert blocked.value.code == "video_first"
        with pytest.raises(StepBlocked) as blocked:
            plan_step(conn, company, "reminder")
        assert blocked.value.code == "form_first"
    assert outbox.events == []


def test_the_video_goes_out_alone_and_the_form_is_planned_after_it(internal, outbox):
    client, headers, company = internal
    email = f"pytest-{uuid4().hex}@example.com"
    _save(client, headers, email, skip=True)
    now = datetime.now(timezone.utc)
    with connect() as conn:
        planned = plan_step(conn, company, "video", now=now)
        assert planned["step"] == "video" and planned["immediate"] is True
        process_due(conn, company_id=company, now=now + timedelta(seconds=5))
    assert outbox.events == [("video", email)]
    row = _row(email)
    assert row["video_sent_at"] is not None and row["form_due_at"] is None and row["sent_at"] is None
    steps = _steps(company)
    assert steps["video"]["sent"] >= 1 and steps["form"]["ready"] >= 1
    with connect() as conn:
        plan_step(conn, company, "form", now=now + timedelta(minutes=2))
        process_due(conn, company_id=company, now=now + timedelta(minutes=3))
    assert outbox.events == [("video", email), ("form", email)]


def test_the_form_is_never_planned_before_its_video(internal, outbox):
    client, headers, company = internal
    email = f"pytest-{uuid4().hex}@example.com"
    _save(client, headers, email, skip=True)
    now = datetime.now(timezone.utc)
    video_at = now + timedelta(days=3)
    with connect() as conn:
        plan_step(conn, company, "video", when=video_at, now=now)
        with pytest.raises(BadSchedule) as early:
            plan_step(conn, company, "form", now=now)
        assert early.value.code == "form_before_video"
        assert early.value.earliest == video_at
        plan_step(conn, company, "form", when=video_at + timedelta(days=1), now=now)
        process_due(conn, company_id=company, now=video_at - timedelta(minutes=1))
        assert outbox.events == []
        process_due(conn, company_id=company, now=video_at + timedelta(seconds=5))
        assert outbox.events == [("video", email)]
        process_due(conn, company_id=company, now=video_at + timedelta(days=1, seconds=5))
    assert outbox.events == [("video", email), ("form", email)]


def test_the_reminder_waits_two_days_after_the_form_and_goes_once(internal, outbox):
    client, headers, company = internal
    email = f"pytest-{uuid4().hex}@example.com"
    _save(client, headers, email, skip=True)
    start = datetime.now(timezone.utc)
    with connect() as conn:
        plan_step(conn, company, "video", now=start)
        process_due(conn, company_id=company, now=start + timedelta(seconds=5))
        plan_step(conn, company, "form", now=start + timedelta(minutes=2))
        process_due(conn, company_id=company, now=start + timedelta(minutes=3))
        assert outbox.events == [("video", email), ("form", email)]

        too_soon = start + timedelta(days=1)
        with pytest.raises(BadSchedule) as refused:
            plan_step(conn, company, "reminder", now=too_soon)
        assert refused.value.code == "too_soon"
        assert refused.value.earliest == start + timedelta(minutes=3) + REMINDER_GAP

        later = start + timedelta(days=4)
        plan_step(conn, company, "reminder", when=later, now=too_soon)
        process_due(conn, company_id=company, now=later - timedelta(minutes=1))
        assert outbox.of("reminder") == []
        process_due(conn, company_id=company, now=later + timedelta(seconds=5))
        process_due(conn, company_id=company, now=later + timedelta(days=1))
    assert outbox.of("reminder") == [email]
    assert _row(email)["reminder_sent_at"] is not None


def test_a_reminder_does_not_go_to_someone_whose_form_never_left(internal, monkeypatch):
    client, headers, company = internal
    email = f"pytest-{uuid4().hex}@example.com"
    _save(client, headers, email, skip=True)
    sent: list[tuple[str, str]] = []

    def only_the_video(pairs, kind="form"):
        for address, _token in pairs:
            sent.append((kind, address))
        if kind == "form":
            return [], [address for address, _token in pairs]
        return list(pairs), []

    monkeypatch.setattr("app.services.campaign_store.smtp_ready", lambda settings=None: True)
    monkeypatch.setattr("app.services.campaign_store.deliver_invitations", only_the_video)
    start = datetime.now(timezone.utc)
    with connect() as conn:
        plan_step(conn, company, "video", now=start)
        process_due(conn, company_id=company, now=start + timedelta(seconds=5))
        plan_step(conn, company, "form", now=start + timedelta(minutes=2))
        process_due(conn, company_id=company, now=start + timedelta(minutes=3))
        later = start + timedelta(days=4)
        plan_step(conn, company, "reminder", when=later, now=later)
        process_due(conn, company_id=company, now=later + timedelta(seconds=5))
    assert ("reminder", email) not in sent
    assert _row(email)["reminder_sent_at"] is None


def test_a_step_can_be_taken_back_only_in_reverse_order(internal, outbox):
    client, headers, company = internal
    email = f"pytest-{uuid4().hex}@example.com"
    _save(client, headers, email, skip=True)
    now = datetime.now(timezone.utc)
    video_at = now + timedelta(days=3)
    form_at = now + timedelta(days=4)
    with connect() as conn:
        plan_step(conn, company, "video", when=video_at, now=now)
        plan_step(conn, company, "form", when=form_at, now=now)
        with pytest.raises(StepBlocked) as blocked:
            cancel_step(conn, company, "video", now=now)
        assert blocked.value.code == "later_step_planned"
        assert cancel_step(conn, company, "form", now=now)["people"] >= 1
        assert _row(email)["form_due_at"] is None and _row(email)["video_due_at"] == video_at
        assert cancel_step(conn, company, "video", now=now)["people"] >= 1
        assert _row(email)["video_due_at"] is None
        with pytest.raises(NothingToSend):
            cancel_step(conn, company, "reminder", now=now)
    assert outbox.events == []


def test_a_step_that_is_already_due_cannot_be_taken_back(internal, outbox):
    client, headers, company = internal
    email = f"pytest-{uuid4().hex}@example.com"
    _save(client, headers, email, skip=True)
    now = datetime.now(timezone.utc)
    with connect() as conn:
        plan_step(conn, company, "video", now=now)
        with pytest.raises(NothingToSend):
            cancel_step(conn, company, "video", now=now + timedelta(seconds=30))
    assert _row(email)["video_due_at"] is not None


def test_the_video_and_form_send_leaves_a_planned_video_alone(internal, outbox):
    client, headers, company = internal
    email = f"pytest-{uuid4().hex}@example.com"
    _save(client, headers, email, skip=True)
    now = datetime.now(timezone.utc)
    video_at = now + timedelta(days=3)
    with connect() as conn:
        plan_step(conn, company, "video", when=video_at, now=now)
    again = client.post("/api/v1/company/invitations/send", headers=headers, json={"mode": "now"})
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "nothing_to_send"
    assert _row(email)["video_due_at"] == video_at


def test_nothing_is_planned_while_a_list_is_unpaid(customer, outbox):
    client, headers, company = customer
    email = f"pytest-{uuid4().hex}@example.com"
    _save(client, headers, email, skip=False)
    roster = client.get("/api/v1/company/invitations", headers=headers).json()
    assert roster["payment"]["status"] == "pending"
    assert roster["payment"]["forms"] >= 1 and roster["payment"]["unit_cents"] == 1000
    assert roster["payment"]["total_cents"] >= 1000

    refused = client.post(
        "/api/v1/company/invitations/step", headers=headers, json={"step": "video", "mode": "now"}
    )
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "payment_pending"
    legacy = client.post("/api/v1/company/invitations/send", headers=headers, json={"mode": "now"})
    assert legacy.status_code == 409
    assert legacy.json()["detail"]["code"] == "payment_pending"
    assert _row(email)["video_due_at"] is None
    assert outbox.events == []

    with connect() as conn:
        conn.execute(
            """
            UPDATE form_charges SET status = 'paid'
            WHERE company_id = %s AND status = 'quoted'
            """,
            (company,),
        )
        conn.commit()
    paid = client.post(
        "/api/v1/company/invitations/step", headers=headers, json={"step": "video", "mode": "now"}
    )
    assert paid.status_code == 200, paid.text
    assert paid.json()["step"] == "video" and paid.json()["immediate"] is True
    assert client.get("/api/v1/company/invitations", headers=headers).json()["payment"]["status"] == "ready"


def test_the_endpoint_needs_a_time_with_its_offset_and_a_known_step(internal, outbox):
    client, headers, _company = internal
    _save(client, headers, f"pytest-{uuid4().hex}@example.com", skip=True)
    missing = client.post(
        "/api/v1/company/invitations/step", headers=headers, json={"step": "video", "mode": "schedule"}
    )
    assert missing.status_code == 422
    naive = client.post(
        "/api/v1/company/invitations/step",
        headers=headers,
        json={"step": "video", "mode": "schedule", "at": "2030-01-01T09:00:00"},
    )
    assert naive.status_code == 422
    assert naive.json()["detail"]["code"] == "bad_schedule"
    unknown = client.post(
        "/api/v1/company/invitations/step", headers=headers, json={"step": "everything", "mode": "now"}
    )
    assert unknown.status_code == 422
    assert client.post("/api/v1/company/invitations/step", json={"step": "video", "mode": "now"}).status_code == 401


def test_the_endpoints_plan_and_take_back_a_scheduled_video(internal, outbox):
    client, headers, _company = internal
    email = f"pytest-{uuid4().hex}@example.com"
    _save(client, headers, email, skip=True)
    at = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
    planned = client.post(
        "/api/v1/company/invitations/step",
        headers=headers,
        json={"step": "video", "mode": "schedule", "at": at},
    )
    assert planned.status_code == 200, planned.text
    assert planned.json()["immediate"] is False
    roster = InvitationRoster.model_validate(client.get("/api/v1/company/invitations", headers=headers).json())
    assert roster.steps.video.waiting >= 1 and roster.steps.video.next_at is not None
    early_form = client.post(
        "/api/v1/company/invitations/step", headers=headers, json={"step": "form", "mode": "now"}
    )
    assert early_form.status_code == 422
    assert early_form.json()["detail"]["code"] == "form_before_video"
    assert early_form.json()["detail"]["earliest"]
    undone = client.post("/api/v1/company/invitations/step/cancel", headers=headers, json={"step": "video"})
    assert undone.status_code == 200, undone.text
    assert undone.json()["people"] >= 1
    nothing = client.post("/api/v1/company/invitations/step/cancel", headers=headers, json={"step": "video"})
    assert nothing.status_code == 409
    assert nothing.json()["detail"]["code"] == "nothing_to_send"
    assert outbox.events == []


def test_the_tutorial_video_is_only_for_a_signed_in_company(internal, tmp_path, monkeypatch):
    client, headers, _company = internal
    clip = tmp_path / "tutorial.mp4"
    clip.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"x" * 64)
    monkeypatch.setenv("TUTORIAL_VIDEO_PATH", str(clip))
    get_settings.cache_clear()
    try:
        assert client.get("/api/v1/company/tutorial-video").status_code == 401
        served = client.get("/api/v1/company/tutorial-video", headers=headers)
        assert served.status_code == 200
        assert served.headers["content-type"] == "video/mp4"
        monkeypatch.setenv("TUTORIAL_VIDEO_PATH", str(tmp_path / "missing.mp4"))
        get_settings.cache_clear()
        missing = client.get("/api/v1/company/tutorial-video", headers=headers)
        assert missing.status_code == 404
        assert missing.json()["detail"]["code"] == "video_not_configured"
    finally:
        get_settings.cache_clear()


def test_the_migration_only_adds_columns_and_leaves_stored_rows_as_they_were(postgres):
    """Running the schema again is harmless, and the new columns are there and nullable."""
    import app.db.session as session

    with connect() as conn:
        before = conn.execute("SELECT count(*) AS n FROM invitations").fetchone()["n"]
        session._schema_ready = False
        session.ensure_schema(conn)
        after = conn.execute("SELECT count(*) AS n FROM invitations").fetchone()["n"]
        columns = {
            row["column_name"]: row["is_nullable"]
            for row in conn.execute(
                "SELECT column_name, is_nullable FROM information_schema.columns WHERE table_name = 'invitations'"
            ).fetchall()
        }
    assert before == after
    assert columns["reminder_due_at"] == "YES" and columns["reminder_sent_at"] == "YES"


# The parts that need no database.


def test_the_reminder_greets_by_the_clock_in_brasilia():
    def at(hour_utc: int) -> datetime:
        return datetime(2026, 12, 7, hour_utc, 30, tzinfo=timezone.utc)

    assert wa.greeting_at(at(8)) == "Bom dia"  # 05:30 in Brasília
    assert wa.greeting_at(at(14)) == "Bom dia"  # 11:30
    assert wa.greeting_at(at(15)) == "Boa tarde"  # 12:30
    assert wa.greeting_at(at(20)) == "Boa tarde"  # 17:30
    assert wa.greeting_at(at(21)) == "Boa noite"  # 18:30
    assert wa.greeting_at(at(6)) == "Boa noite"  # 03:30


def test_the_whatsapp_reminder_is_the_approved_template_for_each_person(monkeypatch):
    posted: list[dict] = []
    monkeypatch.setattr(wa, "_post", lambda settings, payload: posted.append(payload))
    monkeypatch.setattr(
        wa, "get_settings", lambda: Settings(whatsapp_token="t", whatsapp_phone_number_id="123")
    )
    sent, failed = wa.deliver_whatsapp([("5511987654321", "tok-1"), ("5511912345678", "tok-2")], kind="reminder")
    assert failed == [] and len(sent) == 2
    assert [item["to"] for item in posted] == ["5511987654321", "5511912345678"]
    assert {item["template"]["name"] for item in posted} == {"cobra_resposta"}
    assert all("tok-" not in str(item) for item in posted)


def test_the_reminder_email_leaves_from_the_form_sender_and_carries_the_personal_link():
    settings = get_settings()
    reminder = build_invitation_message("pessoa@example.com", "tok-1", settings, kind="reminder")
    form = build_invitation_message("pessoa@example.com", "tok-1", settings)
    assert reminder["From"] == form["From"]
    plain = reminder.get_body(preferencelist=("plain",)).get_content()
    html = reminder.get_body(preferencelist=("html",)).get_content()
    assert "/tool?t=tok-1" in plain and "/tool?t=tok-1" in html
    assert "Você já respondeu o questionário de riscos psicossociais?" in plain
    assert "Caso já tenha respondido, fica nosso agradecimento!" in html
    assert "lembrete" in reminder["Subject"]
    assert reminder["Subject"] != form["Subject"]


def test_a_step_request_knows_only_three_steps_and_two_modes():
    assert StepRequest(step="reminder", mode="now").at is None
    with pytest.raises(ValueError):
        StepRequest(step="everything", mode="now")
    with pytest.raises(ValueError):
        StepRequest(step="video", mode="later")
