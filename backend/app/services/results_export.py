"""Download the results of one round, or of every round, as an Excel workbook.

The workbook holds the same group figures the company page shows: participation,
Cronbach's alpha, the mean and the HSE bands of each scale, the weeks, and the
same cut for each section. It is built from `overview_for_round`, so a figure here
is never a different calculation from the one on the page.

Every sheet is aggregate except one: "Respostas" lists each form as it was answered (the 35
marks and any Anexo B codes), anonymously. A row there is a form, never a person: there is
no email, phone, token, invitation, form id, or date, and the rows are ordered by their
content (section, then marks), not by when they came, so neither position nor time can lead
back to one. Nothing is read from `invitations`. A section is a group label, and its
minimum size is still an open decision, so a small section is exported like it is shown. See
the `TODO(minimum group size)` in company_overview.py: when the minimum is set there,
apply it to the section cuts and to "Respostas" here as well.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from app.services.campaign_store import DEMOGRAPHIC_COLUMNS, ITEM_COLUMNS, list_rounds
from app.services.company_demo import DIMENSION_ORDER
from app.services.hse_questions import ANSWER_SCALES, QUESTIONS
from app.services.company_overview import overview_for_round

LANGS = ("pt-BR", "en")

# Wording follows frontend/src/app/features/tool/hse-it.ts and core/i18n/messages.ts.
SCALE_NAMES = {
    "pt-BR": {
        "overall": "Conjunto das 35 perguntas",
        "demands": "Demandas",
        "control": "Controle",
        "manager": "Apoio da chefia",
        "peer": "Apoio dos colegas",
        "relationships": "Relacionamentos",
        "role": "Papel",
        "change": "Mudança",
    },
    "en": {
        "overall": "All 35 questions",
        "demands": "Demands",
        "control": "Control",
        "manager": "Manager support",
        "peer": "Peer support",
        "relationships": "Relationships",
        "role": "Role",
        "change": "Change",
    },
}

ALPHA_READING = {
    "pt-BR": {
        "excellent": "Acima de 0,90. Consistência muito alta.",
        "good": "De 0,80 a 0,90. Consistência alta.",
        "acceptable": "De 0,70 a 0,80. Consistência aceitável.",
        "questionable": "De 0,60 a 0,70. Consistência frágil.",
        "weak": "Abaixo de 0,60. Os itens desta escala pouco caminham juntos.",
        "unknown": "Não calculado.",
    },
    "en": {
        "excellent": "Above 0.90. Very high consistency.",
        "good": "From 0.80 to 0.90. High consistency.",
        "acceptable": "From 0.70 to 0.80. Acceptable consistency.",
        "questionable": "From 0.60 to 0.70. Fragile consistency.",
        "weak": "Below 0.60. Items on this scale barely move together.",
        "unknown": "Not calculated.",
    },
}

TEXT = {
    "pt-BR": {
        "whole": "Toda a empresa",
        "open": "Aberta",
        "sheet_rounds": "Rodadas",
        "sheet_results": "Resultados",
        "sheet_sections": "Seções",
        "sheet_days": "Dias",
        "sheet_answers": "Respostas",
        "sheet_questions": "Perguntas",
        "sheet_readme": "Leia-me",
        "no_section": "Sem seção",
        "answers_head": ["Rodada", "Seção"],
        "questions": ["Coluna", "Escala", "Item invertido", "Opções de resposta (1 a 5)", "Pergunta"],
        "yes": "Sim",
        "no": "Não",
        "demographics": {
            "age_band": "Faixa etária",
            "gender": "Gênero",
            "education": "Escolaridade",
            "economic_sector": "Setor",
            "org_size": "Porte da organização",
            "employment_bond": "Vínculo",
            "tenure_org": "Tempo na organização",
            "tenure_profession": "Tempo na profissão",
            "work_shift": "Turno",
            "leadership": "Liderança",
            "region": "Região",
        },
        "rounds": ["Rodada", "Aberta em", "Fechada em", "Convidados", "Responderam (%)", "Ainda não (%)",
                   "Último formulário", "Respondentes", "Preferiram não participar"],
        "results": ["Rodada", "Seção", "Escala", "Itens", "Respondentes", "Alfa de Cronbach", "Leitura do alfa",
                    "Média (1 a 5)", "Abaixo do p20", "p20–50", "p50–80", "p80 ou mais"],
        "sections": ["Rodada", "Seção", "Convidados", "Respondentes", "Preferiram não participar"],
        "days": ["Rodada", "Seção", "Dia", "Formulários"],
        "date_format": "dd/mm/yyyy",
        "readme": [
            "Resultados do HSE-IT (35 perguntas)",
            "Empresa: {company}",
            "Rodadas: {rounds}",
            "Gerado em: {generated}",
            "",
            "O que este arquivo é",
            "As abas de números são de grupo, as mesmas da página de resultados. A aba Respostas traz cada formulário como foi respondido, de forma anônima: não há nome, e-mail, telefone, link, data nem código do formulário, e nenhuma coluna leva a uma pessoa.",
            "Um resultado é uma leitura de grupo. Não é um diagnóstico nem um laudo de risco.",
            "",
            "Como ler",
            "Média: de 1 a 5, já com os itens negativos invertidos. Quanto maior, mais favorável a condição.",
            "Faixas: quantas pessoas ficam abaixo do percentil 20, entre o 20 e o 50, entre o 50 e o 80, e no 80 ou acima, comparadas à referência do HSE Management Standards Analysis Tool (136 organizações).",
            "Alfa de Cronbach: mede se as perguntas da escala caminham juntas. Fica em branco quando não há pessoas ou respostas suficientes.",
            "Preferiram não participar: pessoas que abriram o link e escolheram não responder. Contam como link usado (entram em 'Responderam (%)'), mas não são respondentes e não entram em nenhuma média.",
            "Seção: grupo que a empresa marcou na lista com [Nome]. 'Toda a empresa' reúne todas as respostas, com ou sem seção.",
            "Seções muito pequenas permitem reconhecer pessoas. Cuide de quem recebe este arquivo.",
            "",
            "A aba Respostas",
            "Cada linha é um formulário respondido, com as marcas de 1 a 5 exatamente como foram dadas (P01 a P35), sem inverter nenhum item. A aba Perguntas diz a escala, o texto e as opções de cada coluna, e quais itens são invertidos na média.",
            "As linhas ficam em ordem de seção e de marcas, não de chegada, para que a posição não revele quem respondeu. Colunas de perfil (faixa etária, setor etc.) só aparecem se alguém respondeu a elas.",
            "Quem preferiu não participar não tem linha. Uma seção pequena, junto de dados de perfil, pode permitir reconhecer alguém.",
        ],
    },
    "en": {
        "whole": "Whole company",
        "open": "Open",
        "sheet_rounds": "Rounds",
        "sheet_results": "Results",
        "sheet_sections": "Sections",
        "sheet_days": "Days",
        "sheet_answers": "Answers",
        "sheet_questions": "Questions",
        "sheet_readme": "Read me",
        "no_section": "No section",
        "answers_head": ["Round", "Section"],
        "questions": ["Column", "Scale", "Reverse-scored item", "Answer options (1 to 5)", "Question"],
        "yes": "Yes",
        "no": "No",
        "demographics": {
            "age_band": "Age band",
            "gender": "Gender",
            "education": "Education",
            "economic_sector": "Sector",
            "org_size": "Organisation size",
            "employment_bond": "Employment bond",
            "tenure_org": "Time in the organisation",
            "tenure_profession": "Time in the profession",
            "work_shift": "Work shift",
            "leadership": "Leadership",
            "region": "Region",
        },
        "rounds": ["Round", "Opened on", "Closed on", "Invited", "Answered (%)", "Not yet (%)",
                   "Latest form", "Respondents", "Chose not to take part"],
        "results": ["Round", "Section", "Scale", "Items", "Respondents", "Cronbach's alpha", "Alpha reading",
                    "Mean (1 to 5)", "Below p20", "p20–50", "p50–80", "p80 or above"],
        "sections": ["Round", "Section", "Invited", "Respondents", "Chose not to take part"],
        "days": ["Round", "Section", "Day", "Forms"],
        "date_format": "yyyy-mm-dd",
        "readme": [
            "HSE-IT results (35 questions)",
            "Company: {company}",
            "Rounds: {rounds}",
            "Generated on: {generated}",
            "",
            "What this file is",
            "The number sheets are group figures, the same as the results page. The Answers sheet has each form as it was answered, anonymously: there is no name, email, phone, link, date or form code, and no column leads to a person.",
            "A result is a group reading. It is not a diagnosis or a risk report.",
            "",
            "How to read it",
            "Mean: from 1 to 5, with the negatively worded items reversed. Higher is the more favorable condition.",
            "Bands: how many people fall below the 20th percentile, between the 20th and 50th, between the 50th and 80th, and at or above the 80th, against the HSE Management Standards Analysis Tool reference (136 organisations).",
            "Cronbach's alpha: whether the questions of the scale move together. Blank when there are not enough people or answers.",
            "Chose not to take part: people who opened the link and chose not to answer. They count as a used link (inside 'Answered (%)'), but are not respondents and are in no mean.",
            "Section: the group the company marked in the list with [Name]. 'Whole company' is every answer, with or without a section.",
            "A very small section can let people be recognised. Be careful who receives this file.",
            "",
            "The Answers sheet",
            "Each row is one submitted form, with the marks from 1 to 5 exactly as given (P01 to P35), no item reversed. The Questions sheet gives the scale, wording and options of each column, and which items are reversed in the mean.",
            "Rows are in section and marks order, not arrival order, so position does not reveal who answered. Profile columns (age band, sector, etc.) only appear if someone answered them.",
            "People who chose not to take part have no row. A small section, together with profile data, can let someone be recognised.",
        ],
    },
}


class UnknownRound(Exception):
    """The company has no round with that label."""


def export_results(
    conn,
    company_id,
    slug: str,
    company_name: str,
    round_label: str | None = None,
    lang: str = "pt-BR",
    now: datetime | None = None,
) -> tuple[bytes, str]:
    """Return (xlsx bytes, file name) for one round, or every round when round_label is None.

    Only this company's rounds are read. A label the company does not have raises UnknownRound.
    """
    lang = lang if lang in LANGS else "pt-BR"
    # Newest first, with the day a round opened and then the order it was made breaking ties.
    rounds = list_rounds(conn, company_id)
    if round_label is not None:
        rounds = [row for row in rounds if row["label"] == round_label]
        if not rounds:
            raise UnknownRound(round_label)
    # Oldest first, so a long file reads in the order the waves happened.
    rounds = list(reversed(rounds))

    blocks = []
    for row in rounds:
        whole = overview_for_round(conn, company_id, slug, row["label"])
        if whole is None:  # the round vanished between the two reads
            continue
        cuts = [(None, whole)]
        for section in whole.get("sections") or []:
            cut = overview_for_round(conn, company_id, slug, row["label"], section=section["id"])
            if cut is not None:
                cuts.append((section["id"], cut))
        blocks.append(
            {
                "round": row,
                "overview": whole,
                "cuts": cuts,
                "answers": raw_answers(conn, company_id, row["label"]),
            }
        )

    moment = now or datetime.now(timezone.utc)
    workbook = build_workbook(company_name, blocks, lang, moment, only=round_label)
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue(), _file_name(slug, round_label, lang)


def raw_answers(conn, company_id, round_label: str) -> list[dict]:
    """Every form of one round as it was answered, with nothing that leads to a person.

    Reads hse_responses only (never invitations, drafts or declines), and selects no id,
    no date, and no token: the section, the Anexo B codes, and the 35 marks. A form has no
    link to an invitation in the database either, so there is nothing more to leave out.
    Rows come back ordered by what they say, not by when they arrived, so neither the
    position nor the time of a row can be matched to a person. Read only: nothing is written.
    """
    wanted = ("section", *DEMOGRAPHIC_COLUMNS, *ITEM_COLUMNS)
    columns = ", ".join(f"h.{name}" for name in wanted)
    rows = conn.execute(
        f"""
        SELECT {columns}
        FROM hse_responses AS h
        JOIN company_rounds AS r ON r.id = h.round_id
        WHERE h.company_id = %s
          AND r.company_id = %s
          AND r.label = %s
        """,
        (company_id, company_id, round_label),
    ).fetchall()
    forms = [
        {
            "section": row["section"],
            "profile": {name: row[name] for name in DEMOGRAPHIC_COLUMNS},
            "marks": [int(row[name]) for name in ITEM_COLUMNS],
        }
        for row in rows
    ]
    forms.sort(
        key=lambda form: (
            form["section"] is not None,
            form["section"] or "",
            form["marks"],
            [form["profile"][name] or "" for name in DEMOGRAPHIC_COLUMNS],
        )
    )
    return forms


def build_workbook(
    company_name: str,
    blocks: list[dict],
    lang: str,
    moment: datetime,
    only: str | None = None,
) -> Workbook:
    words = TEXT[lang]
    scales = SCALE_NAMES[lang]
    readings = ALPHA_READING[lang]
    workbook = Workbook()

    rounds_sheet = workbook.active
    rounds_sheet.title = words["sheet_rounds"]
    _header(rounds_sheet, words["rounds"])
    results_sheet = workbook.create_sheet(words["sheet_results"])
    _header(results_sheet, words["results"])
    sections_sheet = workbook.create_sheet(words["sheet_sections"])
    _header(sections_sheet, words["sections"])
    days_sheet = workbook.create_sheet(words["sheet_days"])
    _header(days_sheet, words["days"])

    any_section = False
    for block in blocks:
        row = block["round"]
        label = row["label"]
        whole = block["overview"]
        _append(
            rounds_sheet,
            [
                label,
                _day(row["opened_on"]),
                _day(row["closed_on"]) if row["closed_on"] else words["open"],
                row["invited"],
                row["responded_percent"],
                row["waiting_percent"],
                _day(row["latest_response_on"]),
                whole["respondent_count"],
                row["declined"],
            ],
            words["date_format"],
        )
        for section in whole.get("sections") or []:
            any_section = True
            _append(
                sections_sheet,
                [label, section["id"], section["invited"], section["respondents"], section["declined"]],
            )
        for section, overview in block["cuts"]:
            name = words["whole"] if section is None else section
            if overview["respondent_count"]:
                _scale_rows(results_sheet, label, name, overview, scales, readings)
            for day in overview["days"]:
                _append(days_sheet, [label, name, _day(day["day"]), day["count"]], words["date_format"])

    if not any_section:
        workbook.remove(sections_sheet)

    _answers_sheets(workbook, blocks, words, lang, any_section)

    readme = workbook.create_sheet(words["sheet_readme"])
    names = ", ".join(block["round"]["label"] for block in blocks) or "-"
    for line in words["readme"]:
        text = line.format(
            company=company_name,
            rounds=only if only is not None else names,
            generated=moment.strftime("%Y-%m-%d %H:%M UTC"),
        )
        _append(readme, [text])
    readme.column_dimensions["A"].width = 120
    for cell in readme["A"]:
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    for index in (1, 6, 10, 18):  # the title and the three headings
        readme.cell(row=index, column=1).font = Font(bold=True)

    for sheet in workbook.worksheets:
        if sheet is not readme:
            _fit(sheet)
    return workbook


def _answers_sheets(workbook: Workbook, blocks: list[dict], words: dict, lang: str, any_section: bool) -> None:
    """The raw forms, then the legend that says what each column asked."""
    profile_columns = [
        name
        for name in DEMOGRAPHIC_COLUMNS
        if any(form["profile"][name] is not None for block in blocks for form in block.get("answers") or [])
    ]
    sheet = workbook.create_sheet(words["sheet_answers"])
    _header(
        sheet,
        [
            *words["answers_head"],
            *(words["demographics"][name] for name in profile_columns),
            *(f"P{number:02d}" for number in range(1, len(ITEM_COLUMNS) + 1)),
        ],
    )
    for block in blocks:
        label = block["round"]["label"]
        for form in block.get("answers") or []:
            section = form["section"]
            if section is None and any_section:
                section = words["no_section"]
            _append(
                sheet,
                [label, section, *(form["profile"][name] for name in profile_columns), *form["marks"]],
            )

    scales = SCALE_NAMES[lang]
    legend = workbook.create_sheet(words["sheet_questions"])
    _header(legend, words["questions"])
    for number, (scale, reverse, kind, portuguese, english) in enumerate(QUESTIONS, start=1):
        _append(
            legend,
            [
                f"P{number:02d}",
                scales[scale],
                words["yes"] if reverse else words["no"],
                " | ".join(f"{mark} = {text}" for mark, text in enumerate(ANSWER_SCALES[kind][lang], start=1)),
                portuguese if lang == "pt-BR" else english,
            ],
        )


def _scale_rows(sheet, label: str, section: str, overview: dict, scales: dict, readings: dict) -> None:
    alpha = {row["id"]: row for row in overview["alpha"]}
    means = {row["id"]: row["mean"] for row in overview["dimensions"]}
    bands = {row["id"]: row for row in overview["bands"]}
    for scale in ("overall", *DIMENSION_ORDER):
        row = alpha.get(scale)
        if row is None:
            continue
        band = bands.get(scale)
        _append(
            sheet,
            [
                label,
                section,
                scales[scale],
                row["items"],
                row["n"],
                _number(row["alpha"], 3),
                readings.get(row["reading"], ""),
                _number(means.get(scale), 3),
                band["urgent"] if band else None,
                band["improve"] if band else None,
                band["good"] if band else None,
                band["maintain"] if band else None,
            ],
        )


def _header(sheet, titles: list[str]) -> None:
    sheet.append(titles)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    sheet.freeze_panes = "A2"


def _append(sheet, values: list, date_format: str | None = None) -> None:
    """Add one row. Text is always stored as text.

    A section name comes from the company's own file, so one that starts with = + - or @
    must not be read as a formula when the workbook is opened.
    """
    sheet.append(values)
    for cell in sheet[sheet.max_row]:
        if isinstance(cell.value, str):
            cell.data_type = "s"
        elif isinstance(cell.value, (date, datetime)) and date_format:
            cell.number_format = date_format


def _fit(sheet) -> None:
    for index, column in enumerate(sheet.columns, start=1):
        widest = max((len(str(cell.value)) for cell in column if cell.value is not None), default=8)
        sheet.column_dimensions[get_column_letter(index)].width = min(max(widest + 2, 10), 48)


def _day(value) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _number(value, places: int) -> float | None:
    return None if value is None else round(float(value), places)


def _file_name(slug: str, round_label: str | None, lang: str) -> str:
    head = "resultados" if lang == "pt-BR" else "results"
    tail = round_label if round_label is not None else ("todas-as-rodadas" if lang == "pt-BR" else "all-rounds")
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", f"{head}-{slug}-{tail}").strip("-.")
    return f"{safe or head}.xlsx"
