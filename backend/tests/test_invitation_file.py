"""Invitation files: one shape each, and no extra columns."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pytest
from openpyxl import Workbook

from app.services.invitation_file import InvitationFileError, parse_invitation_file, present_address

EXAMPLES = Path(__file__).resolve().parents[2] / "docs" / "tool"


def test_json_example_keeps_only_emails():
    parsed = parse_invitation_file("invitations.json", (EXAMPLES / "invitations.json").read_bytes())
    assert parsed.format == "json"
    assert parsed.emails == ["pessoa.um@example.com", "pessoa.dois@example.com"]


def test_json_rejects_a_bare_array_and_any_other_shape():
    with pytest.raises(InvitationFileError) as bare:
        parse_invitation_file("list.json", b'[{"email":"a@example.com"}]')
    assert bare.value.code == "bad_file"

    with pytest.raises(InvitationFileError) as extra:
        parse_invitation_file(
            "list.json",
            b'{"invitations":[{"email":"a@example.com"}],"company":"x"}',
        )
    assert extra.value.code == "unknown_columns"
    assert extra.value.columns == ["company"]


def test_json_rejects_a_name_and_stores_nothing_from_that_file():
    with pytest.raises(InvitationFileError) as error:
        parse_invitation_file(
            "list.json",
            b'{"invitations":[{"email":"a@example.com","name":"Ada"}]}',
        )
    assert error.value.code == "unknown_columns"
    assert error.value.columns == ["name"]


def test_csv_example_and_semicolon_header():
    comma = parse_invitation_file("invitations.csv", (EXAMPLES / "invitations.csv").read_bytes())
    assert comma.format == "csv"
    assert comma.emails == ["pessoa.um@example.com", "pessoa.dois@example.com"]

    semi = parse_invitation_file(
        "invitations.semicolon.csv",
        (EXAMPLES / "invitations.semicolon.csv").read_bytes(),
    )
    assert semi.emails == ["pessoa.tres@example.com"]


def test_csv_rejects_unknown_columns_and_ignores_empty_rows():
    with pytest.raises(InvitationFileError) as named:
        parse_invitation_file("people.csv", b"email,name\nada@example.com,Ada\n")
    assert named.value.code == "unknown_columns"
    assert named.value.columns == ["name"]

    named_only = parse_invitation_file("people.csv", "nome\nada@example.com\n".encode())
    assert named_only.emails == ["ada@example.com"]
    assert named_only.invalid == ["nome"]

    parsed = parse_invitation_file(
        "people.csv",
        "email\n\npessoa.um@example.com\n,\nPESSOA.UM@example.com\nnot-an-email\n".encode(),
    )
    assert parsed.emails == ["pessoa.um@example.com"]
    assert parsed.duplicates_in_file == ["pessoa.um@example.com"]
    assert parsed.invalid == ["not-an-email"]
    assert parsed.ignored_empty == 2


def test_csv_and_xlsx_without_a_header_keep_the_first_address():
    parsed = parse_invitation_file(
        "people.csv",
        b"pessoa.um@example.com\npessoa.dois@example.com\n",
    )
    assert parsed.emails == ["pessoa.um@example.com", "pessoa.dois@example.com"]
    assert parsed.invalid == []

    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["pessoa.um@example.com"])
    sheet.append(["pessoa.dois@example.com"])
    opened = parse_invitation_file("lista.xlsx", _workbook_bytes(workbook))
    assert opened.emails == ["pessoa.um@example.com", "pessoa.dois@example.com"]


def test_csv_rejects_bytes_that_are_not_utf8():
    with pytest.raises(InvitationFileError) as error:
        parse_invitation_file("people.csv", b"email\n\xff\n")
    assert error.value.code == "bad_file"


def test_xlsx_example_matches_the_csv_example():
    parsed = parse_invitation_file("invitations.xlsx", (EXAMPLES / "invitations.xlsx").read_bytes())
    assert parsed.format == "xlsx"
    assert parsed.emails == ["pessoa.um@example.com", "pessoa.dois@example.com"]


def test_xlsx_reads_the_first_sheet_only_and_rejects_a_second_column():
    workbook = Workbook()
    first = workbook.active
    first.title = "convites"
    first.append(["email"])
    first.append(["pessoa.um@example.com"])
    first.append([""])
    second = workbook.create_sheet("nomes")
    second.append(["nome"])
    second.append(["Ada"])
    data = _workbook_bytes(workbook)

    parsed = parse_invitation_file("lista.xlsx", data)
    assert parsed.format == "xlsx"
    assert parsed.emails == ["pessoa.um@example.com"]
    assert parsed.ignored_empty == 1

    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["email", "cargo"])
    sheet.append(["pessoa.um@example.com", "analista"])
    with pytest.raises(InvitationFileError) as error:
        parse_invitation_file("lista.xlsx", _workbook_bytes(workbook))
    assert error.value.code == "unknown_columns"
    assert "cargo" in error.value.columns


def test_one_column_keeps_an_email_and_a_phone_together():
    parsed = parse_invitation_file(
        "people.csv",
        (
            "email\n"
            "pessoa.um@example.com\n"
            "+55 19 98765-4321\n"
            "(19) 98765-4321\n"
            "019987654321\n"
            "987654321\n"
            "not-an-email\n"
        ).encode(),
    )
    assert parsed.emails == ["pessoa.um@example.com"]
    assert parsed.phones == ["5519987654321"]
    assert parsed.duplicates_in_file == ["5519987654321", "5519987654321"]
    assert parsed.invalid == ["987654321", "not-an-email"]
    assert present_address("5519987654321") == "+55 19 98765-4321"
    assert present_address("551133334444") == "+55 11 3333-4444"


def test_a_number_with_a_country_code_is_kept():
    parsed = parse_invitation_file(
        "people.csv",
        "henrique.f.stephan@gmail.com;\n+4915116976415\n".encode(),
    )
    assert parsed.emails == ["henrique.f.stephan@gmail.com"]
    assert parsed.phones == ["4915116976415"]
    assert parsed.invalid == []
    assert present_address("4915116976415") == "+4915116976415"


def test_contato_header_and_json_accept_either_key():
    parsed = parse_invitation_file(
        "people.csv",
        "contato\npessoa.um@example.com\n".encode(),
    )
    assert parsed.emails == ["pessoa.um@example.com"]
    assert parsed.phones == []

    mixed = parse_invitation_file(
        "list.json",
        b'{"invitations":[{"email":"pessoa.um@example.com"},{"contato":"(19) 98765-4321"}]}',
    )
    assert mixed.emails == ["pessoa.um@example.com"]
    assert mixed.phones == ["5519987654321"]

    with pytest.raises(InvitationFileError) as both:
        parse_invitation_file(
            "list.json",
            b'{"invitations":[{"email":"pessoa.um@example.com","contato":"19987654321"}]}',
        )
    assert both.value.code == "bad_file"


def test_xlsx_reads_a_phone_stored_as_a_number():
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["contato"])
    sheet.append([11987654321])
    sheet.append([11988887777.0])
    parsed = parse_invitation_file("lista.xlsx", _workbook_bytes(workbook))
    assert parsed.phones == ["5511987654321", "5511988887777"]
    assert parsed.emails == []


SECTIONED = (
    "contato\r\n"
    "[ADM]\r\n"
    "+55 18 99111-0001\r\n"
    "+55 18 99111-0002\r\n"
    "[Loja Centro]\r\n"
    "+55 18 99111-0003\r\n"
    "pessoa.um@example.com\r\n"
    "+55 18 99111-0001\r\n"
    "[Fábrica]\r\n"
    "+55 18 99111-0004\r\n"
)


def test_sections_example_in_the_docs_is_valid():
    parsed = parse_invitation_file(
        "invitations.sections.csv", (EXAMPLES / "invitations.sections.csv").read_bytes()
    )
    assert parsed.section_report() == [
        {"name": "Administrativo", "contacts": 2},
        {"name": "Loja Centro", "contacts": 2},
    ]
    assert parsed.issues == []
    assert parsed.invalid == []


def test_a_file_without_tags_is_one_flat_company_list():
    parsed = parse_invitation_file("people.csv", b"email\npessoa.um@example.com\n+55 19 98765-4321\n")
    assert parsed.sections == []
    assert parsed.section_by_address == {}
    assert parsed.section_report() == []
    assert parsed.outside_section == 0
    assert parsed.issues == []


def test_a_tag_opens_a_section_until_the_next_tag():
    parsed = parse_invitation_file("people.csv", SECTIONED.encode())
    assert parsed.sections == ["ADM", "Loja Centro", "Fábrica"]
    assert parsed.section_report() == [
        {"name": "ADM", "contacts": 2},
        {"name": "Loja Centro", "contacts": 2},
        {"name": "Fábrica", "contacts": 1},
    ]
    assert parsed.section_by_address["5518991110001"] == "ADM"
    assert parsed.section_by_address["5518991110003"] == "Loja Centro"
    assert parsed.section_by_address["pessoa.um@example.com"] == "Loja Centro"
    assert parsed.section_by_address["5518991110004"] == "Fábrica"
    # The tags are not contacts.
    assert parsed.invalid == []
    assert len(parsed.phones) == 4
    assert parsed.emails == ["pessoa.um@example.com"]


def test_a_number_in_two_sections_is_reported_with_both_and_kept_once():
    parsed = parse_invitation_file("people.csv", SECTIONED.encode())
    assert parsed.duplicates_in_file == ["5518991110001"]
    assert parsed.section_by_address["5518991110001"] == "ADM"
    duplicates = [item for item in parsed.issues if item.code == "duplicate"]
    assert len(duplicates) == 1
    assert duplicates[0].value == "+55 18 99111-0001"
    assert duplicates[0].sections == ["ADM", "Loja Centro"]
    # The repeat does not count as a contact of the second section.
    assert parsed.section_counts["Loja Centro"] == 2


def test_a_repeat_inside_one_section_names_that_section_once():
    parsed = parse_invitation_file(
        "people.csv",
        b"[A]\n+55 18 99111-0001\n+55 18 99111-0001\n",
    )
    issue = parsed.issues[0]
    assert (issue.code, issue.value, issue.sections) == ("duplicate", "+55 18 99111-0001", ["A"])
    assert parsed.section_counts == {"A": 1}


def test_the_first_row_may_be_a_tag_and_contacts_above_it_have_no_section():
    parsed = parse_invitation_file("people.csv", b"[A]\n+55 18 99111-0001\n")
    assert parsed.sections == ["A"]
    assert parsed.outside_section == 0

    above = parse_invitation_file("people.csv", b"+55 18 99111-0009\n[A]\n+55 18 99111-0001\n")
    assert above.sections == ["A"]
    assert above.outside_section == 1
    assert "5518991110009" not in above.section_by_address
    assert [(item.code, item.count) for item in above.issues] == [("outside_section", 1)]


def test_an_empty_or_repeated_tag_is_reported_not_guessed():
    parsed = parse_invitation_file(
        "people.csv",
        b"[A]\n+55 18 99111-0001\n[B]\n[a]\n+55 18 99111-0002\n",
    )
    # [a] is the same section as [A], read without regard to case. B stays empty.
    assert parsed.sections == ["A", "B"]
    assert parsed.section_counts == {"A": 2, "B": 0}
    assert [(item.code, item.value) for item in parsed.issues] == [
        ("repeated_section", "A"),
        ("empty_section", "B"),
    ]


def test_an_invalid_contact_is_reported_with_its_section():
    parsed = parse_invitation_file("people.csv", b"[A]\nnot-a-contact\n+55 18 99111-0001\n")
    assert parsed.invalid == ["not-a-contact"]
    assert [(item.code, item.value, item.sections) for item in parsed.issues] == [
        ("invalid", "not-a-contact", ["A"]),
    ]


@pytest.mark.parametrize("cell", ["[ADM", "ADM]", "[]", "[  ]", "[A[B]]", "[" + "x" * 61 + "]"])
def test_a_malformed_tag_rejects_the_whole_file(cell):
    with pytest.raises(InvitationFileError) as error:
        parse_invitation_file("people.csv", f"[A]\n+55 18 99111-0001\n{cell}\n+55 18 99111-0002\n".encode())
    assert error.value.code == "bad_section"


def test_semicolon_csv_and_excel_read_sections_the_same_way():
    semi = parse_invitation_file("people.csv", b"contato;\n[A];\n+55 18 99111-0001;\n[B];\n+55 18 99111-0002;\n")
    assert semi.section_by_address == {"5518991110001": "A", "5518991110002": "B"}

    workbook = Workbook()
    sheet = workbook.active
    for value in ("contato", "[A]", "+55 18 99111-0001", "[B]", "pessoa.um@example.com"):
        sheet.append([value])
    book = parse_invitation_file("lista.xlsx", _workbook_bytes(workbook))
    assert book.section_by_address == {"5518991110001": "A", "pessoa.um@example.com": "B"}


def test_a_tag_row_with_a_second_column_is_still_rejected():
    with pytest.raises(InvitationFileError) as error:
        parse_invitation_file("people.csv", b"[A],extra\n+55 18 99111-0001\n")
    assert error.value.code == "unknown_columns"


def _workbook_bytes(workbook: Workbook) -> bytes:
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
