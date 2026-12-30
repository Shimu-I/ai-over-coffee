import re
import tempfile
import time
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from pypdf import PdfReader

from aoc.config import load_config
from aoc.editorial import compose, fixtures
from aoc.editorial.compose import Limits, Selection, Story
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
    def test_sample_edition_is_three_pages_with_all_sections(self):
        ed, pages, text, tmp = build(fixtures.sample_selection(NOW))
        self.addCleanup(tmp.cleanup)
        self.assertEqual(pages, 3)
        self.assertEqual(len(text), 3)
        p1, p2, p3 = text
        for needle in ("AI Over Coffee", "The AI world, one morning at a time", "THE DAILY HEADLINES",
                       "SAMPLE EDITION", "Sample story: Northwind Labs", "WHY IT MATTERS", "Page 1 of 3"):
            self.assertIn(needle, p1)
        for needle in ("UNDERSTANDING AI", "CONCEPT OF THE DAY", "RESEARCH RADAR", "Sample paper:", "Page 2 of 3"):
            self.assertIn(needle, p2)
        for needle in ("YOUR DAILY BRIEF", "WORD SEARCH", "QUICK QUIZ", "TODAY'S 10", "STUDY 5", "Page 3 of 3"):
            self.assertIn(needle, p3)

    def test_todo_has_ten_items_and_study_has_five_all_printed(self):
        ed, pages, text, tmp = build(fixtures.sample_selection(NOW))
        self.addCleanup(tmp.cleanup)
        self.assertEqual(len(ed.todo), 10)
        self.assertEqual(len(ed.study), 5)
        p3 = text[2]
        for item in ed.todo:
            # printed text wraps, so compare on the first few words
            self.assertIn(" ".join(item.split()[:5]), p3)
        for c in ed.study:
            self.assertIn(c.name, p3)

    def test_word_search_words_are_printed_on_the_page(self):
        ed, pages, text, tmp = build(fixtures.sample_selection(NOW))
        self.addCleanup(tmp.cleanup)
        for w in ed.puzzle.words:
            self.assertIn(w, text[2])

    def test_qr_codes_encode_exactly_the_intended_urls_and_not_too_many(self):
        calls = []
        original = render.QrCodeWidget
        render.QrCodeWidget = lambda url, *a, **k: (calls.append(url), original(url, *a, **k))[1]
        try:
            sel = fixtures.sample_selection(NOW)
            ed, pages, text, tmp = build(sel)
            self.addCleanup(tmp.cleanup)
        finally:
            render.QrCodeWidget = original
        expected = {s.url for s in ed.headlines}
        expected.add(ed.research[0].url)
        expected.add(ed.concept.resources[0].url)
        expected.add(ed.study[0].resources[0].url)
        self.assertEqual(set(calls), expected)
        self.assertLessEqual(len(calls), 8, "QR codes should be selective, not on every paragraph")
        self.assertTrue(all(u.startswith("https://") for u in calls))

    def test_real_edition_shows_issue_number_and_no_sample_banner(self):
        ed, pages, text, tmp = build(fixtures.sample_selection(NOW), kind="real", issue=7)
        self.addCleanup(tmp.cleanup)
        self.assertIn("ISSUE NO. 7", text[0])
        self.assertNotIn("SAMPLE EDITION", text[0])

    def test_quiet_day_does_not_invent_stories(self):
        ed, pages, text, tmp = build(Selection([], [], []), kind="real", issue=3)
        self.addCleanup(tmp.cleanup)
        self.assertEqual(pages, 3)
        self.assertIn("quiet news day", text[0])
        self.assertNotIn("Sample", " ".join(text))
        self.assertIn("No research papers cleared the bar", text[1])
        self.assertEqual(len(ed.todo), 10)  # learning content still works with no news

    def test_hostile_text_does_not_break_layout(self):
        evil = Story(title="<b>Bold</b> & \"quoted\" 😀 日本語 " + "Supercalifragilistic" * 6, source="Src & <Co>",
                     url="https://example.com/x?a=1&b=2", published=NOW,
                     summary="Summary with <script>alert(1)</script> and & ampersands. Second sentence is here too.",
                     why="Because <i>reasons</i>.", kind="company")
        ed, pages, text, tmp = build(Selection([evil], [], []))
        self.addCleanup(tmp.cleanup)
        self.assertEqual(pages, 3)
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
