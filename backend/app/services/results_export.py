"""Download the results of one round, or of every round, as an Excel workbook.

The workbook holds the same group figures the company page shows: participation,
Cronbach's alpha, the mean and the HSE bands of each scale, the weeks, and the
same cut for each section. It is built from `overview_for_round`, so a figure here
is never a different calculation from the one on the page.

It is aggregate on purpose (docs/COMPANY_PORTAL.md, "Privacy"). No row is a person: there
is no email, phone, token, invitation, or single answer in it, and no column that could
lead back to one. A section is a group label, and its minimum size is still an open
decision, so a small section is exported like it is shown. See the
`TODO(minimum group size)` in company_overview.py: when the minimum is set there,
apply it to the section cuts here as well.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from app.services.campaign_store import list_rounds
from app.services.company_demo import DIMENSION_ORDER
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
        "sheet_readme": "Leia-me",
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
            "São números de grupo, os mesmos da página de resultados. Não há nome, e-mail, telefone, link nem resposta individual, e nenhuma coluna leva a uma pessoa.",
            "Um resultado é uma leitura de grupo. Não é um diagnóstico nem um laudo de risco.",
            "",
            "Como ler",
            "Média: de 1 a 5, já com os itens negativos invertidos. Quanto maior, mais favorável a condição.",
            "Faixas: quantas pessoas ficam abaixo do percentil 20, entre o 20 e o 50, entre o 50 e o 80, e no 80 ou acima, comparadas à referência do HSE Management Standards Analysis Tool (136 organizações).",
            "Alfa de Cronbach: mede se as perguntas da escala caminham juntas. Fica em branco quando não há pessoas ou respostas suficientes.",
            "Preferiram não participar: pessoas que abriram o link e escolheram não responder. Contam como link usado (entram em 'Responderam (%)'), mas não são respondentes e não entram em nenhuma média.",
            "Seção: grupo que a empresa marcou na lista com [Nome]. 'Toda a empresa' reúne todas as respostas, com ou sem seção.",
            "Seções muito pequenas permitem reconhecer pessoas. Cuide de quem recebe este arquivo.",
        ],
    },
    "en": {
        "whole": "Whole company",
        "open": "Open",
        "sheet_rounds": "Rounds",
        "sheet_results": "Results",
        "sheet_sections": "Sections",
        "sheet_days": "Days",
        "sheet_readme": "Read me",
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
            "These are group figures, the same as the results page. There is no name, email, phone, link or individual answer, and no column leads to a person.",
            "A result is a group reading. It is not a diagnosis or a risk report.",
            "",
            "How to read it",
            "Mean: from 1 to 5, with the negatively worded items reversed. Higher is the more favorable condition.",
            "Bands: how many people fall below the 20th percentile, between the 20th and 50th, between the 50th and 80th, and at or above the 80th, against the HSE Management Standards Analysis Tool reference (136 organisations).",
            "Cronbach's alpha: whether the questions of the scale move together. Blank when there are not enough people or answers.",
            "Chose not to take part: people who opened the link and chose not to answer. They count as a used link (inside 'Answered (%)'), but are not respondents and are in no mean.",
            "Section: the group the company marked in the list with [Name]. 'Whole company' is every answer, with or without a section.",
            "A very small section can let people be recognised. Be careful who receives this file.",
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
        blocks.append({"round": row, "overview": whole, "cuts": cuts})

    moment = now or datetime.now(timezone.utc)
    workbook = build_workbook(company_name, blocks, lang, moment, only=round_label)
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue(), _file_name(slug, round_label, lang)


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
    for index in (1, 6, 10):  # the title and the two headings
        readme.cell(row=index, column=1).font = Font(bold=True)

    for sheet in workbook.worksheets:
        if sheet is not readme:
            _fit(sheet)
    return workbook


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
