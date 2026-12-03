"""Downloading the results of a round, or of every round, as a workbook."""

from __future__ import annotations

import re
from io import BytesIO
from uuid import uuid4

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.db.session import connect
from app.main import app
from app.services.company_simulation import SIMULATED_ROUNDS

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _login(client: TestClient, user: str = "admin", password: str = "admintest") -> dict[str, str]:
    logged = client.post("/api/v1/company/login", json={"username": user, "password": password})
    return {"X-Company-Token": logged.json()["passage"]}


def _book(response):
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith(XLSX)
    return load_workbook(BytesIO(response.content))


def _rows(sheet) -> list[list]:
    return [[cell.value for cell in row] for row in sheet.iter_rows(min_row=2)]


def _every_cell(book) -> list:
    return [cell.value for sheet in book.worksheets for row in sheet.iter_rows() for cell in row]


def _ids(conn, table: str) -> set:
    return {row["id"] for row in conn.execute(f"SELECT id FROM {table}").fetchall()}


def test_a_round_downloads_the_same_figures_the_page_shows(postgres):
    client = TestClient(app)
    headers = _login(client)
    label = SIMULATED_ROUNDS[0]["label"]

    shown = client.get("/api/v1/company/overview", params={"round": label}, headers=headers).json()
    response = client.get("/api/v1/company/results/export", params={"round": label}, headers=headers)
    assert response.headers["content-disposition"] == f'attachment; filename="resultados-internal-{label}.xlsx"'
    assert response.headers["cache-control"] == "no-store"
    book = _book(response)
    assert book.sheetnames[:2] == ["Rodadas", "Resultados"]
    assert book.sheetnames[-1] == "Leia-me"

    rounds = _rows(book["Rodadas"])
    assert [row[0] for row in rounds] == [label]
    assert rounds[0][7] == shown["respondent_count"]

    results = [row for row in _rows(book["Resultados"]) if row[1] == "Toda a empresa"]
    assert {row[0] for row in results} == {label}
    by_scale = {row[2]: row for row in results}
    assert len(by_scale) == 8  # the 35 questions together, and the seven scales
    assert by_scale["Conjunto das 35 perguntas"][4] == shown["respondent_count"]
    for dimension in shown["dimensions"]:
        scale = {
            "demands": "Demandas",
            "control": "Controle",
            "manager": "Apoio da chefia",
            "peer": "Apoio dos colegas",
            "relationships": "Relacionamentos",
            "role": "Papel",
            "change": "Mudança",
        }[dimension["id"]]
        row = by_scale[scale]
        assert row[7] == round(dimension["mean"], 3)
        band = next(item for item in shown["bands"] if item["id"] == dimension["id"])
        assert row[8:12] == [band["urgent"], band["improve"], band["good"], band["maintain"]]
        assert sum(row[8:12]) == shown["respondent_count"]
    assert sum(day[3] for day in _rows(book["Dias"]) if day[1] == "Toda a empresa") == shown["respondent_count"]

    # Every form of the round is on the Respostas sheet, once, as the raw 1 to 5 marks.
    answers = _rows(book["Respostas"])
    assert len(answers) == shown["respondent_count"]
    assert all(row[0] == label for row in answers)
    assert all(isinstance(mark, int) and 1 <= mark <= 5 for row in answers for mark in row[-35:])
    # Ordered by what they say (section, then marks), never by when they arrived.
    keys = [(row[1] or "", row[-35:]) for row in answers]
    assert keys == sorted(keys)


def test_without_a_round_every_round_is_in_one_file(postgres):
    client = TestClient(app)
    headers = _login(client)
    listed = client.get("/api/v1/company/rounds", headers=headers).json()
    book = _book(client.get("/api/v1/company/results/export", headers=headers))
    assert sorted(row[0] for row in _rows(book["Rodadas"])) == sorted(item["label"] for item in listed)
    # Oldest first, so the file reads in the order the waves happened.
    opened = [row[1] for row in _rows(book["Rodadas"]) if row[1] is not None]
    assert opened == sorted(opened)
    assert {row[0] for row in _rows(book["Resultados"])} >= {item["label"] for item in SIMULATED_ROUNDS}

    english = client.get("/api/v1/company/results/export", params={"lang": "en"}, headers=headers)
    assert english.headers["content-disposition"].endswith('-all-rounds.xlsx"')
    translated = _book(english)
    assert translated.sheetnames[0] == "Rounds"
    assert translated["Results"]["C1"].value == "Scale"


def test_the_file_is_aggregate_and_has_nothing_that_leads_to_a_person(postgres):
    client = TestClient(app)
    headers = _login(client)
    book = _book(client.get("/api/v1/company/results/export", headers=headers))
    cells = _every_cell(book)
    text = " ".join(str(value) for value in cells if value is not None).casefold()
    assert "@" not in text
    assert "sim-" not in text  # the stored invitation addresses
    assert "token" not in text and "http" not in text
    headings = {
        str(cell.value).casefold()
        for sheet in book.worksheets
        if sheet.title != "Leia-me"
        for cell in sheet[1]
    }
    assert not headings & {"email", "e-mail", "telefone", "phone", "nome", "name", "link", "token", "id"}


def test_an_unknown_round_or_another_companys_round_is_not_found(postgres):
    client = TestClient(app)
    admin = _login(client)
    artigo = _login(client, "artigo", "voltarassamambanhas")
    mine = SIMULATED_ROUNDS[0]["label"]

    assert client.get("/api/v1/company/results/export", params={"round": "nope"}, headers=admin).status_code == 404
    other = client.get("/api/v1/company/results/export", params={"round": mine}, headers=artigo)
    assert other.status_code == 404
    assert other.json()["detail"]["code"] == "unknown_round"
    # Asking for everything gives another company only its own rounds.
    own = _book(client.get("/api/v1/company/results/export", headers=artigo))
    assert mine not in {row[0] for row in _rows(own["Rodadas"])}

    assert client.get("/api/v1/company/results/export").status_code == 401
    assert client.get("/api/v1/company/results/export", params={"lang": "xx"}, headers=admin).status_code == 422


def test_only_the_admin_downloads_another_companys_results(postgres):
    client = TestClient(app)
    admin = _login(client)
    artigo = _login(client, "artigo", "voltarassamambanhas")

    book = _book(client.get("/api/v1/company/accounts/hse-it/results/export", headers=admin))
    assert {row[0] for row in _rows(book["Rodadas"])}
    assert mine_not_present(book)

    denied = client.get("/api/v1/company/accounts/internal/results/export", headers=artigo)
    assert denied.status_code == 403
    assert denied.json()["detail"]["code"] == "not_admin"
    missing = client.get("/api/v1/company/accounts/nobody/results/export", headers=admin)
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "company_not_found"


def mine_not_present(book) -> bool:
    labels = {row[0] for row in _rows(book["Rodadas"])}
    return not labels & {item["label"] for item in SIMULATED_ROUNDS}


def test_each_section_has_its_own_rows_and_a_hostile_name_is_only_text(postgres, monkeypatch):
    monkeypatch.setattr("app.services.campaign_store.smtp_ready", lambda settings=None: True)
    tag = uuid4().hex[:8]
    hostile = f'=HYPERLINK("http://example.invalid/{tag}")'
    plain = f"Pytest-B-{tag}"
    first = f"pytest-{uuid4().hex}@example.com"
    second = f"pytest-{uuid4().hex}@example.com"
    body = f"contato\r\n[{hostile}]\r\n{first}\r\n[{plain}]\r\n{second}\r\n".encode()
    client = TestClient(app)
    headers = _login(client)
    with connect() as conn:
        before_invites = _ids(conn, "invitations")
        before_uploads = _ids(conn, "invitation_uploads")
        before_answers = _ids(conn, "hse_responses")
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
                    "SELECT email, link_token FROM invitations WHERE email = ANY(%s)", ([first, second],)
                ).fetchall()
            }
            label = conn.execute(
                """
                SELECT r.label FROM company_rounds r JOIN companies c ON c.id = r.company_id
                WHERE c.slug = 'internal' AND r.closed_on IS NULL
                """
            ).fetchone()["label"]
        for token in tokens.values():
            done = client.post(
                "/api/v1/tool/responses", json={"token": token, "answers": [4] * 35, "demographics": {}}
            )
            assert done.status_code == 200, done.text

        book = _book(client.get("/api/v1/company/results/export", params={"round": label}, headers=headers))
        assert "Seções" in book.sheetnames
        sections = {row[1]: row for row in _rows(book["Seções"])}
        assert sections[plain][2:] == [1, 1, 0]
        assert sections[hostile][2:] == [1, 1, 0]
        results = _rows(book["Resultados"])
        assert {row[1] for row in results} >= {"Toda a empresa", plain, hostile}
        assert [row for row in results if row[1] == plain and row[2] == "Conjunto das 35 perguntas"][0][4] == 1

        # The raw forms are on their own sheet: section and the 35 marks, nothing that names a person.
        assert book.sheetnames[-3:] == ["Respostas", "Perguntas", "Leia-me"]
        raw = book["Respostas"]
        assert [cell.value for cell in raw[1]][:2] == ["Rodada", "Seção"]
        assert [cell.value for cell in raw[1]][-35:] == [f"P{n:02d}" for n in range(1, 36)]
        mine = [row for row in _rows(raw) if row[1] in (plain, hostile)]
        assert len(mine) == 2
        assert all(row[0] == label and row[-35:] == [4] * 35 for row in mine)
        assert {len(row) for row in _rows(raw)} == {len(raw[1])}
        assert all(cell.data_type == "s" for row in raw.iter_rows(min_row=2) for cell in row if cell.value == hostile)
        legend = _rows(book["Perguntas"])
        assert [row[0] for row in legend] == [f"P{n:02d}" for n in range(1, 36)]
        english = _book(
            client.get("/api/v1/company/results/export", params={"round": label, "lang": "en"}, headers=headers)
        )
        assert english.sheetnames[-3:] == ["Answers", "Questions", "Read me"]
        assert english["Answers"]["B1"].value == "Section"

        # The hostile name is stored as text on every sheet, never as a formula.
        for sheet in ("Seções", "Resultados", "Dias"):
            cells = [cell for row in book[sheet].iter_rows(min_row=2) for cell in row if cell.value == hostile]
            assert cells, sheet
            assert all(cell.data_type == "s" for cell in cells)
        assert not any(isinstance(value, str) and value.startswith("=") and value != hostile for value in _every_cell(book))

        # A round with no sections has no Seções sheet.
        flat = _book(
            client.get("/api/v1/company/results/export", params={"round": SIMULATED_ROUNDS[0]["label"]}, headers=headers)
        )
        assert "Seções" not in flat.sheetnames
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


def test_the_legend_questions_match_the_scoring_items():
    from app.services.company_demo import ITEMS
    from app.services.hse_questions import QUESTIONS

    assert [(scale, reverse) for scale, reverse, *_ in QUESTIONS] == list(ITEMS)
    assert all(portuguese.strip() and english.strip() for *_, portuguese, english in QUESTIONS)


def test_the_file_name_is_safe_for_any_label():
    from app.services.results_export import _file_name

    assert _file_name("internal", "rodada-1", "pt-BR") == "resultados-internal-rodada-1.xlsx"
    name = _file_name("cnpj-0001", '../a"b\r\nc', "en")
    assert re.fullmatch(r"[A-Za-z0-9._-]+\.xlsx", name)
    assert _file_name("x", None, "en") == "results-x-all-rounds.xlsx"
