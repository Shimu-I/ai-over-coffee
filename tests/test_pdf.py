import tempfile
import time
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from pypdf import PdfReader

from aoc.config import load_config
from aoc.editorial import compose, fixtures
from aoc.editorial.compose import Selection, Story
from aoc.learning import library as lib
from aoc.pdf import fonts, render

from helpers import ROOT

CFG = load_config(ROOT)
LEARNING = lib.load_learning(ROOT)
FONTS = fonts.get_fonts(ROOT)
TZ = ZoneInfo("Asia/Dhaka")
DAY = date(2026, 11, 25)
NOW = datetime(2026, 11, 25, 3, 0, tzinfo=timezone.utc)


def build(sel, kind="sample", issue=None, limits=None):
    ed = compose.compose_edition(sel, LEARNING, CFG, DAY, issue, kind, limits or compose.LIMIT_STEPS[0])
    tmp = tempfile.TemporaryDirectory()
    path = Path(tmp.name) / "t.pdf"
    pages = render.build_pdf(ed, path, FONTS, TZ)
    reader = PdfReader(str(path))
    text = [" ".join((p.extract_text() or "").split()) for p in reader.pages]
    return ed, pages, text, tmp


class PdfTests(unittest.TestCase):
    def test_sample_edition_is_five_pages_with_all_sections(self):
        ed, pages, text, tmp = build(fixtures.sample_selection(NOW))
        self.addCleanup(tmp.cleanup)
        self.assertEqual(pages, 5)
        self.assertEqual(len(text), 5)
        expected = [("AI Over Coffee", "The AI world, one morning at a time", "Sample edition", "Northwind", "Why it matters"),
                    ("More stories", "Sample item: Open-source toolkit", "fresh articles read"),
                    ("Understanding AI", ed.concept.name, "Why it is interesting", "Study five"),
                    ("Research radar", "Sample paper:", "How this paper is made"),
                    ("Think it over", "Brainstorm", "Today's ten")]
        for n, (page, needles) in enumerate(zip(text, expected), 1):
            for needle in needles + (f"Page {n} of 5",):
                self.assertIn(needle, page)

    def test_games_are_gone(self):
        ed, pages, text, tmp = build(fixtures.sample_selection(NOW))
        self.addCleanup(tmp.cleanup)
        joined = " ".join(text).lower()
        for word in ("word search", "quiz", "puzzle"):
            self.assertNotIn(word, joined)

    def test_every_question_todo_and_study_item_is_printed(self):
        ed, pages, text, tmp = build(fixtures.sample_selection(NOW))
        self.addCleanup(tmp.cleanup)
        self.assertEqual((len(ed.questions), len(ed.todo), len(ed.study)), (6, 10, 5))
        for q in ed.questions:
            self.assertIn(q.text, text[4])
        for item in ed.todo:
            self.assertIn(" ".join(item.split()[:5]), text[4])
        for c in ed.study:
            self.assertIn(c.name, text[2])

    def test_always_five_pages_whatever_the_amount_of_news(self):
        s = fixtures.sample_selection(NOW)
        for h, r, a in ((1, 0, 0), (2, 1, 1), (3, 2, 3), (4, 3, 5), (5, 5, 8)):
            with self.subTest(headlines=h, research=r, also=a):
                sel = Selection((s.headlines * 2)[:h], (s.research * 2)[:r], (s.also * 2)[:a], 48, s.by_source)
                ed, pages, text, tmp = build(sel, kind="real", issue=1)
                self.addCleanup(tmp.cleanup)
                self.assertEqual((pages, len(text)), (5, 5))

    def test_every_concept_fits_its_page(self):
        s = fixtures.sample_selection(NOW)
        for c in LEARNING.concepts:
            with self.subTest(concept=c.id):
                ed = compose.compose_edition(s, LEARNING, CFG, DAY, 1, "real", compose.LIMIT_STEPS[0])
                ed.concept = c
                render.Renderer(ed, FONTS, TZ, render.Canvas("unused.pdf")).page3()

    def test_every_story_paper_and_study_item_opens_its_original(self):
        ed = compose.compose_edition(fixtures.sample_selection(NOW), LEARNING, CFG, DAY, 1, "real", compose.LIMIT_STEPS[0])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.pdf"
            render.build_pdf(ed, path, FONTS, TZ)
            links = [{a.get_object()["/A"]["/URI"] for a in page.get("/Annots", [])
                      if "/A" in a.get_object()} for page in PdfReader(str(path)).pages]
        self.assertEqual(links[0], {s.url for s in ed.headlines})
        self.assertEqual(links[1], {s.url for s in ed.also})
        self.assertEqual(links[2], {c.resources[0].url for c in [ed.concept, *ed.study]})
        self.assertEqual(links[3], {s.url for s in ed.research})

    def test_the_last_page_can_be_filled_in(self):
        ed = compose.compose_edition(fixtures.sample_selection(NOW), LEARNING, CFG, DAY, 1, "real", compose.LIMIT_STEPS[0])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.pdf"
            render.build_pdf(ed, path, FONTS, TZ)
            fields = PdfReader(str(path)).get_fields()
        self.assertEqual({f"answer{i + 1}" for i in range(len(ed.questions))} | {f"todo{i + 1}" for i in range(10)}, set(fields))

    def test_real_edition_shows_issue_number_and_no_sample_banner(self):
        ed, pages, text, tmp = build(fixtures.sample_selection(NOW), kind="real", issue=7)
        self.addCleanup(tmp.cleanup)
        self.assertIn("Issue No. 7", text[0])
        self.assertNotIn("Sample edition", text[0])

    def test_quiet_day_does_not_invent_stories(self):
        ed, pages, text, tmp = build(Selection([], [], []), kind="real", issue=3)
        self.addCleanup(tmp.cleanup)
        self.assertEqual(pages, 5)
        self.assertIn("quiet news day", text[0])
        self.assertNotIn("Sample", " ".join(text))
        self.assertIn("No research papers cleared the bar", text[3])
        self.assertEqual(len(ed.todo), 10)  # learning content still works with no news

    def test_hostile_text_does_not_break_layout(self):
        evil = Story(title="<b>Bold</b> & \"quoted\" 😀 日本語 " + "Supercalifragilistic" * 6, source="Src & <Co>",
                     url="https://example.com/x?a=1&b=2", published=NOW,
                     summary="Summary with <script>alert(1)</script> and & ampersands. Second sentence is here too.",
                     why="Because <i>reasons</i>.", kind="company")
        ed, pages, text, tmp = build(Selection([evil], [], []))
        self.addCleanup(tmp.cleanup)
        self.assertEqual(pages, 5)
        joined = " ".join(text)
        self.assertIn("<b>Bold</b>", joined)       # shown literally, never interpreted as markup
        self.assertIn("Because <i>reasons</i>.", joined)
        self.assertNotIn("alert(1)", joined)       # script blocks are stripped from feed text
        self.assertNotIn("😀", joined)

    def test_fast(self):
        t0 = time.monotonic()
        ed, pages, text, tmp = build(fixtures.sample_selection(NOW))
        self.addCleanup(tmp.cleanup)
        self.assertLess(time.monotonic() - t0, 3.0)

    def test_sanitize_handles_accents_and_unknown_scripts(self):
        cov = FONTS.coverage
        self.assertEqual(fonts.sanitize("Café naïve", cov), "Café naïve")
        self.assertEqual(fonts.sanitize("a\u200bb\ufe0f", cov), "ab")
        self.assertEqual(fonts.sanitize("モデル", cov), "?")
        self.assertEqual(fonts.sanitize("x\n\ty", cov), "x  y")


if __name__ == "__main__":
    unittest.main()
