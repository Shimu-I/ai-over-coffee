import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from pypdf import PdfReader
from reportlab.pdfgen import canvas

from aoc import db
from aoc.config import db_path, load_config, load_sources
from aoc.editorial import pipeline
from aoc.editorial.compose import Selection, Story

from helpers import make_root

NOW = datetime(2026, 11, 25, 4, 0, tzinfo=timezone.utc)   # 10:00 in Dhaka
NEWS = [
    ("openai", "Alpha Lab releases open-weights vision model Prism", "Alpha Lab released Prism today. It is open."),
    ("deepmind", "Gamma AI unveils new reasoning benchmark results", "Gamma AI published new results. They cover reasoning."),
    ("nvidia", "Delta Chips announces inference accelerator for data centers", "Delta announced a new chip. It targets inference."),
    ("arxiv_cs_ai", "Scaling laws for sparse mixture models trained on limited data", "We study scaling. Results are promising."),
]


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_root(Path(self.tmp.name))
        self.cfg = load_config(self.root)
        self.conn = db.init_db(db_path(self.cfg, self.root))
        db.sync_sources(self.conn, load_sources(self.root))
        self.n = 0

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def seed(self, items=NEWS, hours=3):
        for src, title, summary in items:
            self.n += 1
            pub = (NOW - timedelta(hours=hours)).isoformat()
            self.conn.execute(
                "INSERT INTO articles(source_id,url,url_norm,title,summary,published_at,fetched_at) VALUES (?,?,?,?,?,?,?)",
                (src, f"https://x.test/{self.n}", f"https://x.test/{self.n}", title, summary, pub, pub))
        self.conn.commit()

    def build(self, **kw):
        return pipeline.build_edition(self.conn, self.cfg, self.root, now=kw.pop("now", NOW), **kw)

    def text(self, path):
        return " ".join(" ".join((p.extract_text() or "").split()) for p in PdfReader(str(path)).pages)

    def test_sample_edition_is_recorded_and_consumes_nothing(self):
        self.seed()
        res = self.build(kind="sample")
        self.assertEqual((res.pages, res.kind), (5, "sample"))
        self.assertTrue(res.path.name.startswith("SAMPLE-"))
        row = self.conn.execute("SELECT * FROM editions WHERE edition_date=?", (res.key,)).fetchone()
        self.assertEqual((row["kind"], row["status"], row["page_count"]), ("sample", "built", 5))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM articles WHERE used_in_edition IS NOT NULL").fetchone()[0], 0)

    def test_real_edition_uses_real_stories_and_marks_them_used(self):
        self.seed()
        res = self.build()
        self.assertEqual(res.key, "2026-11-25")
        self.assertEqual(res.pages, 5)
        text = self.text(res.path)
        self.assertIn("Alpha Lab releases open-weights vision model Prism", text)
        self.assertIn("Scaling laws for sparse mixture models", text)   # research radar
        self.assertIn("Issue No. 1", text)
        used = self.conn.execute("SELECT COUNT(*) FROM articles WHERE used_in_edition='2026-11-25'").fetchone()[0]
        self.assertEqual(used, 4)

    def test_second_build_same_day_reuses_the_file(self):
        self.seed()
        first = self.build()
        second = self.build()
        self.assertTrue(second.reused)
        self.assertEqual(second.path, first.path)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM editions WHERE kind='real'").fetchone()[0], 1)

    def test_rebuild_releases_and_reselects_the_same_stories(self):
        self.seed()
        self.build()
        again = self.build(rebuild=True)
        self.assertFalse(again.reused)
        self.assertEqual(again.story_count, 4)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM articles WHERE used_in_edition='2026-11-25'").fetchone()[0], 4)

    def test_failed_rebuild_changes_nothing(self):
        self.seed()
        self.build()
        with mock.patch.object(pipeline, "build_pdf", side_effect=RuntimeError("boom")):
            with self.assertRaises(pipeline.BuildError):
                self.build(rebuild=True)
        row = self.conn.execute("SELECT status, story_count FROM editions WHERE edition_date='2026-11-25'").fetchone()
        self.assertEqual((row["status"], row["story_count"]), ("built", 4))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM articles WHERE used_in_edition='2026-11-25'").fetchone()[0], 4)

    def test_next_day_never_repeats_yesterdays_stories_and_counts_issues(self):
        self.seed()
        self.build()
        tomorrow = NOW + timedelta(days=1)
        self.seed([("openai", "Zeta Cloud launches managed fine-tuning service for developers", "Zeta launched a service. It is managed.")],
                  hours=2)
        # keep the new story fresh relative to tomorrow
        self.conn.execute("UPDATE articles SET published_at=? WHERE title LIKE 'Zeta%'", ((tomorrow - timedelta(hours=2)).isoformat(),))
        self.conn.commit()
        res = self.build(now=tomorrow)
        text = self.text(res.path)
        self.assertIn("Zeta Cloud launches managed fine-tuning", text)
        self.assertNotIn("Alpha Lab releases open-weights", text)
        self.assertIn("Issue No. 2", text)

    def test_preview_does_not_use_up_stories(self):
        self.seed()
        res = self.build(kind="preview")
        self.assertEqual(res.kind, "preview")
        self.assertIn("Preview:", self.text(res.path))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM articles WHERE used_in_edition IS NOT NULL").fetchone()[0], 0)
        real = self.build()
        self.assertEqual(real.story_count, 4)

    def test_empty_database_still_produces_an_honest_quiet_edition(self):
        res = self.build()
        self.assertEqual((res.pages, res.story_count), (5, 0))
        self.assertIn("quiet news day", self.text(res.path))

    def test_an_emailed_edition_whose_pdf_is_gone_can_be_built_again(self):
        # what a forced cloud run does: the database remembers the send, the new machine has no PDF
        self.seed()
        res = self.build()
        with self.conn:
            self.conn.execute("UPDATE editions SET status='sent', sent_at='x' WHERE edition_date=?", (res.key,))
            self.conn.execute("INSERT INTO delivery_log(edition_date, attempted_at, ok) VALUES (?, 'x', 1)", (res.key,))
        res.path.unlink()
        again = self.build()
        self.assertFalse(again.reused)
        row = self.conn.execute("SELECT status, sent_at FROM editions WHERE edition_date=?", (res.key,)).fetchone()
        self.assertEqual((row["status"], row["sent_at"]), ("built", None))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM delivery_log").fetchone()[0], 1)

    def test_cannot_rebuild_an_edition_that_was_already_emailed(self):
        self.seed()
        res = self.build()
        self.conn.execute("UPDATE editions SET status='sent' WHERE edition_date=?", (res.key,))
        self.conn.commit()
        with self.assertRaises(pipeline.BuildError):
            self.build(rebuild=True)

    def test_oversized_content_is_fitted_to_exactly_five_pages(self):
        def long_story(i):
            return Story(title=" ".join(f"word{j}x" for j in range(40)) + f" story{i}", source="Src",
                         url=f"https://x.test/{i}", published=NOW, kind="company", why="Why.", article_ids=[],
                         summary=". ".join(" ".join(["detail"] * 14) for _ in range(8)) + ".")
        sel = Selection([long_story(i) for i in range(5)], [long_story(10 + i) for i in range(3)],
                        [long_story(20 + i) for i in range(6)])
        with mock.patch.object(pipeline, "select_stories", return_value=sel):
            res = self.build(kind="preview")
        self.assertEqual(res.pages, 5)
        self.assertGreaterEqual(res.story_count, 7)

    def test_validate_pdf_catches_wrong_page_count_and_missing_file(self):
        bad = Path(self.tmp.name) / "one.pdf"
        c = canvas.Canvas(str(bad), pageCompression=0)
        for i in range(40):
            c.drawString(72, 800 - i * 15, f"Line {i}: only one page with some text on it, but not three pages at all.")
        c.save()
        problems = pipeline.validate_pdf(bad, 3, "AI Over Coffee")
        self.assertTrue(any("expected 3 pages" in p for p in problems), problems)
        self.assertEqual(pipeline.validate_pdf(Path(self.tmp.name) / "nope.pdf"), ["PDF file is missing or too small"])

    def test_bad_timezone_falls_back_to_utc(self):
        self.cfg["schedule"]["timezone"] = "Not/AZone"
        self.assertEqual(pipeline.get_tz(self.cfg), timezone.utc)


if __name__ == "__main__":
    unittest.main()
