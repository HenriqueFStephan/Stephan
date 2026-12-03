"""Sections: a `[Name]` row in the list becomes a group the link already knows."""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from app.db.session import SCHEMA_PATH, connect
from app.main import app


def _ids(conn, table: str) -> set:
    return {row["id"] for row in conn.execute(f"SELECT id FROM {table}").fetchall()}


def _admin(client: TestClient) -> dict[str, str]:
    logged = client.post("/api/v1/company/login", json={"username": "admin", "password": "admintest"})
    return {"X-Company-Token": logged.json()["passage"]}


def _phone() -> tuple[str, str]:
    national = "118" + f"{uuid4().int % 100_000_000:08d}"
    return "55" + national, f"+55 11 {national[2:7]}-{national[7:]}"


def test_schema_adds_the_section_to_the_link_and_to_the_answer_only():
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    assert "ALTER TABLE invitations ADD COLUMN IF NOT EXISTS section text" in sql
    assert "ALTER TABLE hse_responses ADD COLUMN IF NOT EXISTS section text" in sql
    # The draft is keyed by the link and the section is read from the invitation, so it needs no copy.
    assert "ALTER TABLE hse_drafts ADD COLUMN IF NOT EXISTS section" not in sql


def test_a_list_with_sections_is_checked_stored_answered_and_read_by_section(postgres, monkeypatch):
    monkeypatch.setattr("app.services.campaign_store.whatsapp_ready", lambda settings=None: True)
    monkeypatch.setattr("app.services.campaign_store.smtp_ready", lambda settings=None: True)
    tag = uuid4().hex[:8]
    a, b = f"Pytest-A-{tag}", f"Pytest-B-{tag}"
    one_digits, one = _phone()
    two_digits, two = _phone()
    mail = f"pytest-{uuid4().hex}@example.com"
    body = (
        f"contato\r\n[{a}]\r\n{one}\r\n{mail}\r\n[{b}]\r\n{two}\r\n{one}\r\n[Pytest-Empty-{tag}]\r\n"
    ).encode()
    client = TestClient(app)
    headers = _admin(client)
    with connect() as conn:
        before_invites = _ids(conn, "invitations")
        before_uploads = _ids(conn, "invitation_uploads")
        before_answers = _ids(conn, "hse_responses")
    try:
        quote = client.post(
            "/api/v1/company/invitations/quote",
            headers=headers,
            files={"file": ("lista.csv", body, "text/csv")},
        )
        assert quote.status_code == 200, quote.text
        report = quote.json()
        assert report["forms"] == 3
        assert report["sections"] == [
            {"name": a, "contacts": 2},
            {"name": b, "contacts": 1},
            {"name": f"Pytest-Empty-{tag}", "contacts": 0},
        ]
        assert report["outside_section"] == 0
        codes = {(issue["code"], issue["value"], tuple(issue["sections"])) for issue in report["issues"]}
        assert ("duplicate", one, (a, b)) in codes
        assert ("empty_section", f"Pytest-Empty-{tag}", (f"Pytest-Empty-{tag}",)) in codes
        # Nothing was stored by the check.
        with connect() as conn:
            assert conn.execute("SELECT 1 FROM invitations WHERE phone = %s", (one_digits,)).fetchone() is None

        placed = client.post(
            "/api/v1/company/invitations",
            headers=headers,
            data={"skip": "1"},
            files={"file": ("lista.csv", body, "text/csv")},
        )
        assert placed.status_code == 200, placed.text
        result = placed.json()
        assert result["accepted"] == 3
        assert result["sections"][0] == {"name": a, "contacts": 2}
        assert result["duplicates_in_file"] == [one]
        assert any(i["code"] == "duplicate" and i["sections"] == [a, b] for i in result["issues"])

        with connect() as conn:
            stored = {
                row["address"]: row
                for row in conn.execute(
                    """
                    SELECT coalesce(email, phone) AS address, section, link_token
                    FROM invitations
                    WHERE coalesce(email, phone) = ANY(%s)
                    """,
                    ([one_digits, two_digits, mail],),
                ).fetchall()
            }
        # The first place a number was listed wins. The repeat does not move it.
        assert stored[one_digits]["section"] == a
        assert stored[mail]["section"] == a
        assert stored[two_digits]["section"] == b

        # The person opens the link and answers. Nothing about the section is sent.
        for digits, expected in ((one_digits, a), (two_digits, b)):
            answered = client.post(
                "/api/v1/tool/responses",
                json={"token": stored[digits]["link_token"], "answers": [4] * 35, "demographics": {}},
            )
            assert answered.status_code == 200, answered.text
            assert expected not in answered.text

        with connect() as conn:
            company = conn.execute("SELECT id FROM companies WHERE slug = 'internal'").fetchone()
            open_round = conn.execute(
                "SELECT label FROM company_rounds WHERE company_id = %s AND closed_on IS NULL",
                (company["id"],),
            ).fetchone()
            saved = conn.execute(
                "SELECT section FROM hse_responses WHERE id <> ALL(%s::uuid[]) ORDER BY submitted_on",
                (list(before_answers),),
            ).fetchall()
        assert sorted(row["section"] for row in saved) == sorted([a, b])
        label = open_round["label"]

        whole = client.get("/api/v1/company/overview", params={"round": label}, headers=headers)
        assert whole.status_code == 200
        body_whole = whole.json()
        assert body_whole["section"] is None
        listed = {row["id"]: row for row in body_whole["sections"]}
        assert listed[a] == {"id": a, "invited": 2, "respondents": 1, "declined": 0}
        assert listed[b] == {"id": b, "invited": 1, "respondents": 1, "declined": 0}
        assert body_whole["respondent_count"] >= 2

        only_a = client.get(
            "/api/v1/company/overview",
            params={"round": label, "section": a},
            headers=headers,
        )
        assert only_a.status_code == 200
        cut = only_a.json()
        assert cut["section"] == a
        assert cut["respondent_count"] == 1
        assert cut["alpha"][0]["n"] == 1
        # The picker keeps every section even while one is selected.
        assert {row["id"] for row in cut["sections"]} >= {a, b}
        assert "@" not in only_a.text

        # Several sections at once pool into one group. One section is still one name.
        pooled = client.get(
            "/api/v1/company/overview",
            params={"round": label, "section": [a, b]},
            headers=headers,
        )
        assert pooled.status_code == 200, pooled.text
        both = pooled.json()
        assert both["section"] is None
        assert both["selected_sections"] == [a, b]
        assert both["respondent_count"] == 2
        assert both["alpha"][0]["n"] == 2
        assert cut["selected_sections"] == [a]
        assert body_whole["selected_sections"] == []
        # Naming a section twice does not count its forms twice.
        again = client.get(
            "/api/v1/company/overview",
            params={"round": label, "section": [a, a]},
            headers=headers,
        ).json()
        assert again["respondent_count"] == 1
        # One unknown name among known ones is still unknown.
        mixed = client.get(
            "/api/v1/company/overview",
            params={"round": label, "section": [a, f"Pytest-None-{tag}"]},
            headers=headers,
        )
        assert mixed.status_code == 404
        assert mixed.json()["detail"]["code"] == "unknown_section"

        unknown = client.get(
            "/api/v1/company/overview",
            params={"round": label, "section": f"Pytest-None-{tag}"},
            headers=headers,
        )
        assert unknown.status_code == 404
        assert unknown.json()["detail"]["code"] == "unknown_section"

        # Another company never sees these sections, and cannot filter by them.
        artigo = client.post(
            "/api/v1/company/login", json={"username": "artigo", "password": "voltarassamambanhas"}
        )
        other_headers = {"X-Company-Token": artigo.json()["passage"]}
        with connect() as conn:
            other_round = conn.execute(
                """
                SELECT r.label FROM company_rounds r JOIN companies c ON c.id = r.company_id
                WHERE c.slug = 'hse-it' AND r.closed_on IS NULL
                """
            ).fetchone()["label"]
        theirs = client.get(
            "/api/v1/company/overview",
            params={"round": other_round, "section": a},
            headers=other_headers,
        )
        assert theirs.status_code == 404
    finally:
        with connect() as conn:
            new_answers = _ids(conn, "hse_responses") - before_answers
            new_invites = _ids(conn, "invitations") - before_invites
            new_uploads = _ids(conn, "invitation_uploads") - before_uploads
            if new_answers:
                conn.execute("DELETE FROM hse_responses WHERE id = ANY(%s)", (list(new_answers),))
            if new_invites:
                conn.execute("DELETE FROM invitations WHERE id = ANY(%s)", (list(new_invites),))
            if new_uploads:
                conn.execute("DELETE FROM form_charges WHERE upload_id = ANY(%s)", (list(new_uploads),))
                conn.execute("DELETE FROM invitation_uploads WHERE id = ANY(%s)", (list(new_uploads),))
            conn.commit()


def test_a_flat_list_has_no_sections_anywhere(postgres, monkeypatch):
    monkeypatch.setattr("app.services.campaign_store.smtp_ready", lambda settings=None: True)
    mail = f"pytest-{uuid4().hex}@example.com"
    client = TestClient(app)
    headers = _admin(client)
    with connect() as conn:
        before_invites = _ids(conn, "invitations")
        before_uploads = _ids(conn, "invitation_uploads")
        before_answers = _ids(conn, "hse_responses")
    try:
        placed = client.post(
            "/api/v1/company/invitations",
            headers=headers,
            data={"skip": "1"},
            files={"file": ("lista.csv", f"email\n{mail}\n".encode(), "text/csv")},
        )
        assert placed.status_code == 200, placed.text
        assert placed.json()["sections"] == []
        assert placed.json()["issues"] == []
        with connect() as conn:
            row = conn.execute("SELECT section, link_token FROM invitations WHERE email = %s", (mail,)).fetchone()
            assert row["section"] is None
        answered = client.post(
            "/api/v1/tool/responses",
            json={"token": row["link_token"], "answers": [3] * 35, "demographics": {}},
        )
        assert answered.status_code == 200
        with connect() as conn:
            saved = conn.execute(
                "SELECT section FROM hse_responses WHERE id <> ALL(%s::uuid[])", (list(before_answers),)
            ).fetchall()
        assert [item["section"] for item in saved] == [None]
    finally:
        with connect() as conn:
            for table, before in (
                ("hse_responses", before_answers),
                ("invitations", before_invites),
            ):
                new = _ids(conn, table) - before
                if new:
                    conn.execute(f"DELETE FROM {table} WHERE id = ANY(%s)", (list(new),))
            new_uploads = _ids(conn, "invitation_uploads") - before_uploads
            if new_uploads:
                conn.execute("DELETE FROM form_charges WHERE upload_id = ANY(%s)", (list(new_uploads),))
                conn.execute("DELETE FROM invitation_uploads WHERE id = ANY(%s)", (list(new_uploads),))
            conn.commit()


def test_a_malformed_tag_is_refused_and_nothing_is_stored(postgres):
    client = TestClient(app)
    headers = _admin(client)
    digits, typed = _phone()
    refused = client.post(
        "/api/v1/company/invitations",
        headers=headers,
        data={"skip": "1"},
        files={"file": ("lista.csv", f"contato\n[Loja\n{typed}\n".encode(), "text/csv")},
    )
    assert refused.status_code == 400
    assert refused.json()["detail"]["code"] == "bad_section"
    with connect() as conn:
        assert conn.execute("SELECT 1 FROM invitations WHERE phone = %s", (digits,)).fetchone() is None
