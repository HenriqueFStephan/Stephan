"""Checks for the NR-1 page update and the public link report."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from apply_law_page import apply_file, merge_updates  # noqa: E402
from check_public_links import classify, collect_urls  # noqa: E402
from run_weekly_law_research import Paper, rejection_reason  # noqa: E402

AS_OF = date(2026, 12, 16)


def portaria(**overrides: object) -> Paper:
    fields: dict[str, object] = {
        "title": "Portaria MTE nº 10, de 1º de dezembro de 2026",
        "url": "https://www.in.gov.br/web/dou/-/portaria-mte-n-10",
        "journal": "Ministério do Trabalho e Emprego",
        "category": "nr-1-update",
        "publication_type": "official-norm",
        "confidence": 0.9,
        "summary": "Altera o capítulo 1.5 da NR-1.",
        "published": date(2026, 12, 1),
        "page_title_pt": "Portaria MTE nº 10/2026",
        "page_body_pt": "A portaria altera o capítulo 1.5 da NR-1.",
        "page_title_en": "MTE Ordinance No. 10/2026",
        "page_body_en": "The ordinance amends chapter 1.5 of NR-1.",
    }
    fields.update(overrides)
    return Paper(**fields)  # type: ignore[arg-type]


class ResearchFilterTest(unittest.TestCase):
    def test_accepts_a_real_nr1_amendment(self) -> None:
        self.assertIsNone(rejection_reason(portaria(), 0.7, as_of=AS_OF, max_age_days=31))

    def test_rejects_a_journal_article(self) -> None:
        paper = portaria(publication_type="journal-article", peer_reviewed=True, url="https://doi.org/10.1000/x")
        self.assertEqual(rejection_reason(paper, 0.7, as_of=AS_OF), "not an official amendment of NR-1")

    def test_rejects_a_guide(self) -> None:
        paper = portaria(publication_type="official-guide")
        self.assertEqual(rejection_reason(paper, 0.7, as_of=AS_OF), "not an official amendment of NR-1")

    def test_accepts_a_supreme_court_ruling_and_rejects_a_retelling(self) -> None:
        ruling = portaria(
            publication_type="official-ruling",
            url="https://jurisprudencia.stf.jus.br/pages/search/despacho1794753/false",
            journal="Supremo Tribunal Federal",
            summary="Suspende sanções de itens da NR-1.",
        )
        self.assertIsNone(rejection_reason(ruling, 0.7, as_of=AS_OF, max_age_days=200))
        retelling = portaria(
            publication_type="official-ruling",
            url="https://www.example.com/nr-1-stf",
            journal="Supremo Tribunal Federal",
        )
        reason = rejection_reason(retelling, 0.7, as_of=AS_OF, max_age_days=200)
        self.assertIn("not on an official domain", reason or "")

    def test_rejects_an_update_without_page_text(self) -> None:
        paper = portaria(page_body_en="")
        reason = rejection_reason(paper, 0.7, as_of=AS_OF)
        self.assertIsNotNone(reason)
        self.assertIn("public page text", reason or "")


class PageMergeTest(unittest.TestCase):
    def test_leaves_the_page_alone_when_nothing_is_new(self) -> None:
        existing = [
            {
                "id": "already",
                "date": "2024-08-27",
                "url": "https://www.gov.br/portaria-1419.pdf",
                "pt": {"title": "Já está", "body": "Texto."},
                "en": {"title": "Already", "body": "Text."},
            }
        ]
        merged, count = merge_updates(
            existing,
            [
                {
                    "id": "already",
                    "date": "2024-08-27",
                    "url": "https://www.gov.br/portaria-1419.pdf",
                    "pt": {"title": "Já está", "body": "Texto."},
                    "en": {"title": "Already", "body": "Text."},
                },
                {"id": "half", "date": "2026-12-01", "url": "https://www.in.gov.br/x", "pt": {"title": "Só título"}},
            ],
        )
        self.assertEqual(count, 0)
        self.assertEqual(merged, existing)

    def test_appends_one_new_amendment_and_keeps_the_newest_first(self) -> None:
        existing = [
            {
                "id": "older",
                "date": "2020-03-09",
                "url": "https://www.gov.br/nr-1",
                "pt": {"title": "Antiga", "body": "Texto."},
                "en": {"title": "Older", "body": "Text."},
            }
        ]
        incoming = {
            "id": "newer",
            "date": "2026-12-01",
            "url": "https://www.in.gov.br/portaria-nova",
            "pt": {"title": "Nova", "body": "Altera a NR-1."},
            "en": {"title": "New", "body": "Amends NR-1."},
        }
        merged, count = merge_updates(existing, [incoming])
        self.assertEqual(count, 1)
        self.assertEqual([item["id"] for item in merged], ["newer", "older"])

    def test_stamps_the_check_date_when_the_week_is_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            page = root / "law-updates.json"
            page.write_text(json.dumps({"checked": "2026-12-09", "updates": []}), encoding="utf-8")
            incoming = root / "page_updates.json"
            incoming.write_text(
                json.dumps({"generated_for": "2026-12-16", "updates": []}),
                encoding="utf-8",
            )
            self.assertEqual(apply_file(page, incoming), 0)
            saved = json.loads(page.read_text(encoding="utf-8"))
            self.assertEqual(saved["checked"], "2026-12-16")
            self.assertEqual(saved["updates"], [])
            self.assertEqual(apply_file(page, incoming), 0)


class LinkCheckTest(unittest.TestCase):
    def test_classify(self) -> None:
        self.assertEqual(classify(200, None), "ok")
        self.assertEqual(classify(206, None), "ok")
        self.assertEqual(classify(404, None), "broken")
        self.assertEqual(classify(403, None), "unconfirmed")
        self.assertEqual(classify(None, "URLError"), "broken")

    def test_collects_displayed_links_and_skips_the_address_lookup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "home.component.ts").write_text(
                'export const SRC = "https://www.ilo.org/resource/news/example";\n',
                encoding="utf-8",
            )
            (root / "cadastro.component.ts").write_text(
                'fetch(`https://viacep.com.br/ws/${cep}/json/`);\n',
                encoding="utf-8",
            )
            (root / "home.component.spec.ts").write_text(
                'const hidden = "https://example.com/only-in-a-test";\n',
                encoding="utf-8",
            )
            urls = dict(collect_urls(root))
        self.assertEqual(list(urls), ["https://www.ilo.org/resource/news/example"])


if __name__ == "__main__":
    unittest.main()
