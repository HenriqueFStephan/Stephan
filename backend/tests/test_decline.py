"""A person can prefer not to take part. It uses the link up and is counted without a name."""

from __future__ import annotations

from io import BytesIO
from uuid import uuid4

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.db.session import SCHEMA_PATH, connect
from app.main import app


def _ids(conn, table: str) -> set:
    return {row["id"] for row in conn.execute(f"SELECT id FROM {table}").fetchall()}


def _admin(client: TestClient) -> dict[str, str]:
    logged = client.post("/api/v1/company/login", json={"username": "admin", "password": "admintest"})
    return {"X-Company-Token": logged.json()["passage"]}


def test_the_decline_table_holds_nothing_that_points_at_a_person():
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    start = sql.index("CREATE TABLE IF NOT EXISTS hse_declines")
    table = sql[start : sql.index(");", start)]
    for word in ("email", "phone", "token", "invitation", "upload"):
        assert word not in table
    assert "section text" in table


def test_declining_uses_the_link_counts_as_answered_and_is_counted_by_section(postgres, monkeypatch):
    monkeypatch.setattr("app.services.campaign_store.smtp_ready", lambda settings=None: True)
    tag = uuid4().hex[:8]
    a, b = f"Pytest-A-{tag}", f"Pytest-B-{tag}"
    first, second, third = (f"pytest-{uuid4().hex}@example.com" for _ in range(3))
    body = f"contato\r\n[{a}]\r\n{first}\r\n{second}\r\n[{b}]\r\n{third}\r\n".encode()
    client = TestClient(app)
    headers = _admin(client)
    with connect() as conn:
        before = {table: _ids(conn, table) for table in ("invitations", "invitation_uploads", "hse_responses", "hse_declines")}
    try:
        placed = client.post(
            "/api/v1/company/invitations",
            headers=headers,
            data={"skip": "1"},
            files={"file": ("lista.csv", body, "text/csv")},
        )
        assert placed.status_code == 200, placed.text
        with connect() as conn:
            tokens = {
                row["email"]: row["link_token"]
                for row in conn.execute(
                    "SELECT email, link_token FROM invitations WHERE email = ANY(%s)", ([first, second, third],)
                ).fetchall()
            }
            label = conn.execute(
                """
                SELECT r.label FROM company_rounds r JOIN companies c ON c.id = r.company_id
                WHERE c.slug = 'internal' AND r.closed_on IS NULL
                """
            ).fetchone()["label"]
        before_rounds = {row["label"]: row for row in client.get("/api/v1/company/rounds", headers=headers).json()}[label]

        # An unfinished form is saved first. Declining drops it.
        draft = client.post(
            "/api/v1/tool/drafts",
            json={"token": tokens[first], "place": "ask", "index": 3, "demographics": {}, "answers": [2] * 3 + [None] * 32},
        )
        assert draft.status_code == 200, draft.text
        declined = client.post("/api/v1/tool/decline", json={"token": tokens[first]})
        assert declined.status_code == 200, declined.text
        assert declined.json() == {"saved": True}
        with connect() as conn:
            status = conn.execute("SELECT status, submitted_at FROM invitations WHERE email = %s", (first,)).fetchone()
            row = conn.execute(
                "SELECT * FROM hse_declines WHERE id <> ALL(%s::uuid[])", (list(before["hse_declines"]),)
            ).fetchone()
            gone = conn.execute(
                "SELECT 1 FROM hse_drafts WHERE link_token_hash = encode(sha256(%s::bytea), 'hex')",
                (tokens[first].encode(),),
            ).fetchone()
        assert gone is None
        assert status["status"] == "submitted" and status["submitted_at"] is not None
        # The count carries the section and the day, and nothing that leads to the person.
        assert row["section"] == a and row["declined_on"] is not None
        assert set(row.keys()) == {"id", "company_id", "round_id", "declined_on", "section"}

        # The link is used up, for every way of using it.
        assert client.post("/api/v1/tool/access", json={"token": tokens[first]}).status_code == 409
        assert client.post("/api/v1/tool/decline", json={"token": tokens[first]}).status_code == 409
        again = client.post(
            "/api/v1/tool/responses", json={"token": tokens[first], "answers": [4] * 35, "demographics": {}}
        )
        assert again.status_code == 409
        # An answer after a decline is not stored either.
        with connect() as conn:
            assert _ids(conn, "hse_responses") == before["hse_responses"]

        # Another person in the same list still answers normally.
        answered = client.post(
            "/api/v1/tool/responses", json={"token": tokens[third], "answers": [4] * 35, "demographics": {}}
        )
        assert answered.status_code == 200

        shown = {row["label"]: row for row in client.get("/api/v1/company/rounds", headers=headers).json()}[label]
        assert shown["declined"] == before_rounds["declined"] + 1
        assert shown["invited"] == before_rounds["invited"]  # read after the list was placed
        # Complete from the point of view of the link: the decline and the answer both count.
        overview = client.get("/api/v1/company/overview", params={"round": label}, headers=headers).json()
        listed = {item["id"]: item for item in overview["sections"]}
        assert listed[a] == {"id": a, "invited": 2, "respondents": 0, "declined": 1}
        assert listed[b] == {"id": b, "invited": 1, "respondents": 1, "declined": 0}
        assert overview["declined"] == before_rounds["declined"] + 1
        only_a = client.get("/api/v1/company/overview", params={"round": label, "section": a}, headers=headers).json()
        assert only_a["declined"] == 1 and only_a["respondent_count"] == 0
        only_b = client.get("/api/v1/company/overview", params={"round": label, "section": b}, headers=headers).json()
        assert only_b["declined"] == 0 and only_b["respondent_count"] == 1

        # The download carries the number too, on the round and on the section.
        sheet = client.get("/api/v1/company/results/export", params={"round": label}, headers=headers)
        book = load_workbook(BytesIO(sheet.content))
        assert [cell.value for cell in book["Rodadas"][1]][-1] == "Preferiram não participar"
        assert [row for row in book["Rodadas"].iter_rows(min_row=2, values_only=True)][0][-1] == overview["declined"]
        sections = {row[1]: row for row in book["Seções"].iter_rows(min_row=2, values_only=True)}
        assert sections[a][2:] == (2, 0, 1) and sections[b][2:] == (1, 1, 0)
        assert "@" not in " ".join(str(cell.value) for sh in book.worksheets for row in sh.iter_rows() for cell in row if cell.value)
    finally:
        with connect() as conn:
            for table in ("hse_responses", "hse_declines", "invitations"):
                new = _ids(conn, table) - before[table]
                if new:
                    conn.execute(f"DELETE FROM {table} WHERE id = ANY(%s)", (list(new),))
            new_uploads = _ids(conn, "invitation_uploads") - before["invitation_uploads"]
            if new_uploads:
                conn.execute("DELETE FROM form_charges WHERE upload_id = ANY(%s)", (list(new_uploads),))
                conn.execute("DELETE FROM invitation_uploads WHERE id = ANY(%s)", (list(new_uploads),))
            conn.commit()


def test_a_wrong_or_short_token_cannot_decline(postgres):
    client = TestClient(app)
    assert client.post("/api/v1/tool/decline", json={"token": "x" * 40}).status_code == 404
    assert client.post("/api/v1/tool/decline", json={"token": "short"}).status_code == 422
    assert client.post("/api/v1/tool/decline", json={}).status_code == 422
