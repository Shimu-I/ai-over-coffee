import os
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from aoc import db
from aoc.config import load_config
from aoc.maintenance import housekeeping

from helpers import ROOT

NOW = datetime(2026, 12, 14, 3, 0, tzinfo=timezone.utc)


def iso(dt):
    return dt.replace(microsecond=0).isoformat()


class HousekeepingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "output").mkdir()
        (self.root / "logs").mkdir()
        self.cfg = load_config(ROOT)
        self.conn = db.init_db(self.root / "t.db")
        self.addCleanup(self.conn.close)
        db.sync_sources(self.conn, [{"id": "s", "name": "S", "kind": "company"}])

    def pdf(self, name, size=100):
        p = self.root / "output" / name
        p.write_bytes(b"x" * size)
        return p

    def edition(self, key, kind, days_old, pdf):
        self.conn.execute("INSERT INTO editions(edition_date,pdf_path,status,page_count,built_at,attempts,kind) VALUES (?,?,?,?,?,0,?)",
                          (key, str(pdf), "sent", 3, iso(NOW - timedelta(days=days_old)), kind))
        self.conn.commit()

    def test_old_pdfs_go_but_recent_ones_and_history_stay(self):
        old_real, new_real = self.pdf("old.pdf"), self.pdf("new.pdf")
        old_sample, new_sample = self.pdf("s_old.pdf"), self.pdf("s_new.pdf")
        self.edition("2026-09-01", "real", 100, old_real)
        self.edition("2026-12-13", "real", 1, new_real)
        self.edition("sample-old", "sample", 10, old_sample)
        self.edition("sample-new", "sample", 2, new_sample)
        res = housekeeping(self.conn, self.cfg, self.root, NOW)
        self.assertFalse(old_real.exists()); self.assertFalse(old_sample.exists())
        self.assertTrue(new_real.exists()); self.assertTrue(new_sample.exists())
        keys = {r[0] for r in self.conn.execute("SELECT edition_date FROM editions")}
        self.assertEqual(keys, {"2026-09-01", "2026-12-13", "sample-new"})   # real history kept, old sample forgotten
        self.assertEqual(res.pdfs_removed, 2)
        self.assertEqual(res.bytes_freed, 200)

    def test_old_articles_runs_and_seen_rows_are_pruned(self):
        def art(i, days_old):
            t = iso(NOW - timedelta(days=days_old))
            self.conn.execute("INSERT INTO articles(source_id,url,url_norm,title,fetched_at,published_at) VALUES ('s',?,?,?,?,?)",
                              (f"u{i}", f"u{i}", f"t{i}", t, t))
            return i
        art(1, 90); art(2, 5)
        self.conn.execute("INSERT INTO article_seen VALUES (1,'s',?)", (iso(NOW),))
        self.conn.execute("INSERT INTO collection_runs(source_id,started_at,status) VALUES ('s',?,'ok')", (iso(NOW - timedelta(days=200)),))
        self.conn.execute("INSERT INTO collection_runs(source_id,started_at,status) VALUES ('s',?,'ok')", (iso(NOW - timedelta(days=1)),))
        self.conn.commit()
        res = housekeeping(self.conn, self.cfg, self.root, NOW)
        self.assertEqual([r[0] for r in self.conn.execute("SELECT title FROM articles")], ["t2"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM article_seen").fetchone()[0], 0)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM collection_runs").fetchone()[0], 1)
        self.assertEqual((res.articles_removed, res.runs_removed), (1, 1))

    def test_crashed_build_leftovers_and_old_rotated_logs(self):
        stale = self.pdf("x.building.pdf"); fresh = self.pdf("y.building.pdf")
        os.utime(stale, (time.time() - 7200, time.time() - 7200))
        (self.root / "logs" / "aoc.log").write_text("current")
        old, recent = self.root / "logs" / "aoc.log.3", self.root / "logs" / "aoc.log.1"
        old.write_text("old"); recent.write_text("recent")
        os.utime(old, (time.time() - 40 * 86400,) * 2)
        res = housekeeping(self.conn, self.cfg, self.root, NOW)
        self.assertFalse(stale.exists()); self.assertTrue(fresh.exists())
        self.assertFalse(old.exists()); self.assertTrue(recent.exists())
        self.assertTrue((self.root / "logs" / "aoc.log").exists())
        self.assertEqual(res.log_files_removed, 1)

    def test_nothing_to_do_is_fine_and_idempotent(self):
        a = housekeeping(self.conn, self.cfg, self.root, NOW)
        b = housekeeping(self.conn, self.cfg, self.root, NOW)
        self.assertEqual((a.pdfs_removed, b.articles_removed, b.bytes_freed), (0, 0, 0))
        self.assertIn("freed 0.0 MB", b.summary())


if __name__ == "__main__":
    unittest.main()
