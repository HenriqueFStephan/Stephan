"""Closing the open round starts the next one."""

from __future__ import annotations

import hashlib
from contextlib import contextmanager
from datetime import date
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api.v1.company import require_internal
from app.db.session import connect
from app.main import app
from app.services.campaign_store import (
    close_round_and_open_next,
    list_invitations,
    list_rounds,
    next_round_label,
)
from app.services.company_accounts import CompanySession


def _admin(client: TestClient) -> dict[str, str]:
    logged = client.post("/api/v1/company/login", json={"username": "admin", "password": "admintest"})
    return {"X-Company-Token": logged.json()["passage"]}


def _artigo(client: TestClient) -> dict[str, str]:
    logged = client.post(
        "/api/v1/company/login", json={"username": "artigo", "password": "voltarassamambanhas"}
    )
    return {"X-Company-Token": logged.json()["passage"]}


@contextmanager
def _company(rounds: list[tuple[str, date, date | None]]):
    """A throwaway company with these rounds (label, opened, closed), removed afterwards."""
    company_id = uuid4()
    slug = f"pytest-{company_id.hex[:10]}"
    with connect() as conn:
        conn.execute("INSERT INTO companies (id, slug, name) VALUES (%s, %s, 'Pytest Co')", (company_id, slug))
        for label, opened, closed in rounds:
            conn.execute(
                "INSERT INTO company_rounds (id, company_id, label, opened_on, closed_on) VALUES (%s, %s, %s, %s, %s)",
                (uuid4(), company_id, label, opened, closed),
            )
        conn.commit()
    try:
        yield company_id, slug
    finally:
        with connect() as conn:
            conn.execute("DELETE FROM invitations WHERE company_id = %s", (company_id,))
            conn.execute("DELETE FROM invitation_uploads WHERE company_id = %s", (company_id,))
            conn.execute("DELETE FROM company_rounds WHERE company_id = %s", (company_id,))
            conn.execute("DELETE FROM companies WHERE id = %s", (company_id,))
            conn.commit()


def _invite(conn, company_id, label: str, *, sent: bool, status: str = "pending") -> None:
    round_id = conn.execute(
        "SELECT id FROM company_rounds WHERE company_id = %s AND label = %s", (company_id, label)
    ).fetchone()["id"]
    upload_id = uuid4()
    conn.execute(
        "INSERT INTO invitation_uploads (id, company_id, round_id, source_name, format) VALUES (%s, %s, %s, 'x.csv', 'csv')",
        (upload_id, company_id, round_id),
    )
    token = uuid4().hex
    conn.execute(
        """
        INSERT INTO invitations (
            id, company_id, round_id, upload_id, email, channel, link_token, link_token_hash,
            status, submitted_at, sent_at
        )
        VALUES (%s, %s, %s, %s, %s, 'email', %s, %s, %s, %s, %s)
        """,
        (
            uuid4(),
            company_id,
            round_id,
            upload_id,
            f"pytest-{uuid4().hex}@example.com",
            token,
            hashlib.sha256(token.encode()).hexdigest(),
            status,
            "2026-11-01T10:00:00+00:00" if status == "submitted" else None,
            "2026-11-01T09:00:00+00:00" if sent else None,
        ),
    )
    conn.commit()


def _open_labels(conn, company_id) -> list[str]:
    return [
        row["label"]
        for row in conn.execute(
            "SELECT label FROM company_rounds WHERE company_id = %s AND closed_on IS NULL", (company_id,)
        ).fetchall()
    ]


def test_the_next_label_continues_the_last_one():
    assert next_round_label({"1", "2", "3", "4"}, "4") == "5"
    assert next_round_label({"rodada-1"}, "rodada-1") == "rodada-2"
    assert next_round_label({"9"}, "9") == "10"
    assert next_round_label({"1", "2"}, "1") == "3"  # a taken label is skipped
    assert next_round_label({"Março"}, "Março") == "rodada-2"
    assert next_round_label({"Wave 7b", "x"}, "Wave 7b") == "rodada-3"


def test_closing_ends_the_open_round_and_starts_the_next(postgres):
    client = TestClient(app)
    with _company([("2", date(2026, 6, 1), date(2026, 8, 21)), ("3", date(2026, 9, 1), None)]) as (company_id, slug):
        with connect() as conn:
            _invite(conn, company_id, "3", sent=True)
            _invite(conn, company_id, "3", sent=True, status="submitted")

        done = client.post(f"/api/v1/company/accounts/{slug}/rounds/close", headers=_admin(client))
        assert done.status_code == 200, done.text
        assert done.json() == {"closed_label": "3", "opened_label": "4"}

        with connect() as conn:
            assert _open_labels(conn, company_id) == ["4"]
            rows = {row["label"]: row for row in conn.execute(
                "SELECT label, opened_on, closed_on FROM company_rounds WHERE company_id = %s", (company_id,)
            ).fetchall()}
            assert rows["3"]["closed_on"] is not None
            assert rows["4"]["closed_on"] is None and rows["4"]["opened_on"] == rows["3"]["closed_on"]
            # The answers and the links stay in the round they came from.
            shown = {row["label"]: row for row in list_rounds(conn, company_id)}
            assert shown["3"]["invited"] == 2
            assert shown["4"]["invited"] == 0
            assert [row["label"] for row in list_rounds(conn, company_id)] == ["4", "3", "2"]
            # The next list goes to the new round.
            assert list_invitations(conn, company_id)["round_label"] == "4"


def test_a_round_after_nine_and_two_closes_in_one_day_keep_their_order(postgres):
    client = TestClient(app)
    headers = _admin(client)
    with _company([("9", date(2026, 9, 1), None)]) as (company_id, slug):
        first = client.post(f"/api/v1/company/accounts/{slug}/rounds/close", headers=headers)
        second = client.post(f"/api/v1/company/accounts/{slug}/rounds/close", headers=headers)
        assert first.json() == {"closed_label": "9", "opened_label": "10"}
        assert second.json() == {"closed_label": "10", "opened_label": "11"}
        with connect() as conn:
            assert _open_labels(conn, company_id) == ["11"]
            # "10" opened and closed on the same day as "11" opened: still newest first.
            assert [row["label"] for row in list_rounds(conn, company_id)] == ["11", "10", "9"]


def test_forms_that_have_not_left_block_the_close_and_change_nothing(postgres):
    client = TestClient(app)
    headers = _admin(client)
    with _company([("3", date(2026, 9, 1), None)]) as (company_id, slug):
        with connect() as conn:
            _invite(conn, company_id, "3", sent=False)
            _invite(conn, company_id, "3", sent=False)
            _invite(conn, company_id, "3", sent=True)
        blocked = client.post(f"/api/v1/company/accounts/{slug}/rounds/close", headers=headers)
        assert blocked.status_code == 409
        assert blocked.json()["detail"] == {"code": "unsent_invitations", "count": 2}
        with connect() as conn:
            assert _open_labels(conn, company_id) == ["3"]
            assert len(list_rounds(conn, company_id)) == 1
            conn.execute("UPDATE invitations SET sent_at = now() WHERE company_id = %s", (company_id,))
            conn.commit()
        assert client.post(f"/api/v1/company/accounts/{slug}/rounds/close", headers=headers).status_code == 200


def test_a_company_with_every_round_closed_gets_the_next_opened(postgres):
    with _company([("1", date(2026, 3, 1), date(2026, 4, 1))]) as (company_id, _slug):
        with connect() as conn:
            done = close_round_and_open_next(conn, company_id)
            conn.commit()
            assert done == {"closed_label": None, "opened_label": "2"}
            assert _open_labels(conn, company_id) == ["2"]


def test_a_company_that_never_had_a_round_has_nothing_to_close(postgres):
    client = TestClient(app)
    with _company([]) as (_company_id, slug):
        response = client.post(f"/api/v1/company/accounts/{slug}/rounds/close", headers=_admin(client))
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "no_open_round"


def test_only_the_admin_closes_a_round(postgres):
    client = TestClient(app)
    with _company([("1", date(2026, 3, 1), None)]) as (company_id, slug):
        artigo = _artigo(client)
        for path in (f"/api/v1/company/accounts/{slug}/rounds/close", "/api/v1/company/rounds/close"):
            denied = client.post(path, headers=artigo)
            assert denied.status_code == 403
            assert denied.json()["detail"]["code"] == "not_admin"
            assert client.post(path).status_code == 401
        missing = client.post("/api/v1/company/accounts/nobody-here/rounds/close", headers=_admin(client))
        assert missing.status_code == 404
        assert missing.json()["detail"]["code"] == "company_not_found"
        with connect() as conn:
            assert _open_labels(conn, company_id) == ["1"]


def test_the_admin_closes_its_own_round(postgres):
    """Run against a throwaway company standing in for the admin, so the real rounds are left alone."""
    client = TestClient(app)
    with _company([("rodada-1", date(2026, 9, 1), None)]) as (company_id, slug):
        app.dependency_overrides[require_internal] = lambda: CompanySession(company_id, "admin", "internal", "Uso interno")
        try:
            done = client.post("/api/v1/company/rounds/close")
        finally:
            app.dependency_overrides.pop(require_internal, None)
        assert done.status_code == 200
        assert done.json() == {"closed_label": "rodada-1", "opened_label": "rodada-2"}
        with connect() as conn:
            assert _open_labels(conn, company_id) == ["rodada-2"]
