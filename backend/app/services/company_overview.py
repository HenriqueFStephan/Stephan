"""Group reading for one company round, from the forms stored for that round."""

from __future__ import annotations

from datetime import date, datetime

from app.services.campaign_store import ITEM_COLUMNS
from app.services.company_demo import build_overview, favourable_scores

# A smaller split can identify people. The page leaves it out.
MIN_SECTOR_SIZE = 5

# TODO(minimum group size): a section is a split like a sector, so the same risk applies,
# and the smallest real one has 5 people. Agreed with the client to decide the minimum
# later, so a section is not held back here yet. Apply it where `section` filters the
# rows, and to the `sections` list. See "Small groups" in docs/COMPANY_PORTAL.md.


class UnknownSection(Exception):
    """The round has no invitation in a section with that name."""


def overview_for_round(
    conn,
    company_id,
    slug: str,
    label: str,
    section: str | None = None,
) -> dict | None:
    """Return the round's aggregate, or None when this company has no round with that label.

    section narrows every figure to the forms that came through that section's links.
    The section list is always the whole round, so the page can switch between them.
    A name the round does not have raises UnknownSection.
    """
    wave = conn.execute(
        """
        SELECT id
        FROM company_rounds
        WHERE company_id = %s
          AND label = %s
        """,
        (company_id, label),
    ).fetchone()
    if wave is None:
        return None
    sections = _sections_of_round(conn, company_id, wave["id"])
    if section is not None and section not in {item["id"] for item in sections}:
        raise UnknownSection(section)
    scope = "" if section is None else "AND section = %s"
    params: tuple = (company_id, wave["id"]) if section is None else (company_id, wave["id"], section)
    rows = conn.execute(
        f"""
        SELECT submitted_on, economic_sector, {", ".join(ITEM_COLUMNS)}
        FROM hse_responses
        WHERE company_id = %s
          AND round_id = %s
          {scope}
        """,
        params,
    ).fetchall()
    people = []
    for row in rows:
        raw = [int(row[column]) for column in ITEM_COLUMNS]
        people.append(
            {
                "sector": row["economic_sector"] or "",
                "day": _as_date(row["submitted_on"]),
                "scores": favourable_scores(raw),
            }
        )
    overview = build_overview(
        people,
        source="recorded",
        company_id=slug,
        min_sector_size=MIN_SECTOR_SIZE,
    )
    overview["section"] = section
    overview["sections"] = sections
    overview["declined"] = int(
        conn.execute(
            f"""
            SELECT count(*) AS n
            FROM hse_declines
            WHERE company_id = %s
              AND round_id = %s
              {scope}
            """,
            params,
        ).fetchone()["n"]
    )
    return overview


def _sections_of_round(conn, company_id, round_id) -> list[dict]:
    """Every section the round's invitations carry, with how many were invited and answered.

    Counts only. Nothing here points at a person. Empty when the company gave no sections.
    """
    invited = conn.execute(
        """
        SELECT section, count(*) AS invited
        FROM invitations
        WHERE company_id = %s
          AND round_id = %s
          AND section IS NOT NULL
        GROUP BY section
        ORDER BY section
        """,
        (company_id, round_id),
    ).fetchall()
    answered = {
        row["section"]: int(row["respondents"])
        for row in conn.execute(
            """
            SELECT section, count(*) AS respondents
            FROM hse_responses
            WHERE company_id = %s
              AND round_id = %s
              AND section IS NOT NULL
            GROUP BY section
            """,
            (company_id, round_id),
        ).fetchall()
    }
    declined = {
        row["section"]: int(row["declined"])
        for row in conn.execute(
            """
            SELECT section, count(*) AS declined
            FROM hse_declines
            WHERE company_id = %s
              AND round_id = %s
              AND section IS NOT NULL
            GROUP BY section
            """,
            (company_id, round_id),
        ).fetchall()
    }
    return [
        {
            "id": row["section"],
            "invited": int(row["invited"]),
            "respondents": answered.get(row["section"], 0),
            "declined": declined.get(row["section"], 0),
        }
        for row in invited
    ]


def _as_date(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])
