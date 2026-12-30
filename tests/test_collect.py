import json
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from aoc import db
from aoc.collectors import collect

NOW = datetime(2026, 11, 25, 6, 0, tzinfo=timezone.utc)


def rss(items):
    body = "".join(
        f"<item><title>{t}</title><link>{u}</link><description>{t} summary text goes here. More detail.</description>"
        f"<pubDate>{format_datetime(d)}</pubDate></item>" for t, u, d in items)
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>{body}</channel></rss>'.encode()


FEEDS = {
    "/a.xml": rss([
        ("Fresh story one about models", "https://news.test/one?utm_source=feed", NOW - timedelta(hours=3)),
        ("Fresh story two about chips", "https://news.test/two", NOW - timedelta(hours=5)),
        ("Ancient story from long ago", "https://news.test/old", NOW - timedelta(days=60)),
        ("Story dated in the future", "https://news.test/future", NOW + timedelta(days=30)),
    ]),
    "/b.xml": rss([("Fresh story one about models", "https://www.news.test/one/", NOW - timedelta(hours=2))]),
    "/disc.xml": rss([("Discovered feed story here", "https://disc.test/x", NOW - timedelta(hours=1))]),
}


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/boom":
            self.send_response(500); self.end_headers(); return
        if self.path == "/garbage":
            body = b"<html>nope</html>"
        elif self.path in FEEDS:
            if self.headers.get("If-None-Match") == '"e"':
                self.send_response(304); self.end_headers(); return
            body = FEEDS[self.path]
        else:
            self.send_response(404); self.end_headers(); return
        self.send_response(200)
        self.send_header("ETag", '"e"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def log_message(self, *a):
        pass


class CollectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = db.init_db(Path(self.tmp.name) / "t.db")
        self.cfg = {"collect": {"workers": 4, "timeout_seconds": 5, "retries": 0,
                                "max_items_per_feed": 80, "max_age_days": 14}}
        b = self.base
        db.sync_sources(self.conn, [
            {"id": "a", "name": "A", "kind": "company", "feed_url": b + "/a.xml"},
            {"id": "b", "name": "B", "kind": "industry", "feed_url": b + "/b.xml"},
            {"id": "bad", "name": "Bad", "kind": "industry", "feed_url": b + "/boom"},
            {"id": "junk", "name": "Junk", "kind": "industry", "feed_url": b + "/garbage"},
            {"id": "nofeed", "name": "NoFeed", "kind": "company", "feed_url": None},
            {"id": "disc", "name": "Disc", "kind": "company", "feed_url": None},
        ])

    def tearDown(self):
        self.conn.close(); self.tmp.cleanup()

    def run_collect(self, **kw):
        return collect.collect_all(self.conn, self.cfg, now=NOW,
                                   probe_feeds={"disc": self.base + "/disc.xml"}, **kw)

    def by_id(self, summary):
        return {r.id: r for r in summary.results}

    def test_first_run(self):
        r = self.by_id(self.run_collect())
        self.assertEqual(r["a"].status, "ok")
        # Feeds run concurrently, so which of a/b stores the shared story first is not fixed.
        # Between them there are 3 distinct stories (the 60-day-old one is skipped).
        self.assertEqual(r["a"].new + r["b"].new, 3)
        self.assertEqual(r["bad"].status, "error")
        self.assertIn("HTTP 500", r["bad"].error)
        self.assertEqual(r["junk"].status, "error")
        self.assertTrue(r["junk"].error.startswith("parse:"))
        self.assertEqual(r["nofeed"].status, "no_feed")
        self.assertEqual(r["disc"].status, "ok")  # feed found by the probe is used

    def test_old_items_are_skipped_and_future_dates_distrusted(self):
        self.run_collect()
        titles = {x["title"] for x in self.conn.execute("SELECT title FROM articles")}
        self.assertNotIn("Ancient story from long ago", titles)
        fut = self.conn.execute("SELECT published_at FROM articles WHERE url LIKE '%future'").fetchone()
        self.assertIsNone(fut["published_at"])

    def test_same_story_from_two_sources_is_stored_once_and_remembered(self):
        self.run_collect()
        n = self.conn.execute("SELECT COUNT(*) FROM articles WHERE url_norm = 'https://news.test/one'").fetchone()[0]
        self.assertEqual(n, 1)
        seen = self.conn.execute("SELECT source_id FROM article_seen").fetchall()
        self.assertEqual(len(seen), 1)
        self.assertIn(seen[0]["source_id"], ("a", "b"))

    def test_second_run_uses_etag_and_adds_nothing(self):
        self.run_collect()
        r = self.by_id(self.run_collect())
        self.assertEqual(r["a"].status, "not_modified")
        self.assertEqual(sum(x.new for x in r.values()), 0)

    def test_failures_counted_then_reset_on_recovery(self):
        self.run_collect()
        self.run_collect()
        row = self.conn.execute("SELECT consecutive_failures, last_error FROM sources WHERE id='bad'").fetchone()
        self.assertEqual(row["consecutive_failures"], 2)
        self.assertIn("500", row["last_error"])
        self.conn.execute("UPDATE sources SET feed_url = ? WHERE id='bad'", (self.base + "/b.xml",))
        self.conn.commit()
        self.run_collect()
        row = self.conn.execute("SELECT consecutive_failures, last_error FROM sources WHERE id='bad'").fetchone()
        self.assertEqual(row["consecutive_failures"], 0)
        self.assertIsNone(row["last_error"])

    def test_one_bad_source_does_not_stop_the_others_and_runs_are_logged(self):
        s = self.run_collect()
        self.assertEqual(len(s.failed), 2)
        self.assertGreater(s.new_total, 0)
        runs = self.conn.execute("SELECT COUNT(*) FROM collection_runs").fetchone()[0]
        self.assertEqual(runs, 5)  # every source with a feed URL, but not the one without

    def test_progress_callback_and_only_filter(self):
        seen = []
        self.run_collect(progress=seen.append, only={"a", "nofeed"})
        self.assertEqual(sorted(r.id for r in seen), ["a", "nofeed"])

    def test_load_probe_feeds(self):
        root = Path(self.tmp.name)
        (root / "data").mkdir()
        (root / "data" / "probe_report.json").write_text(json.dumps({"results": [
            {"id": "x", "status": "ok_discovered", "feed_url": "https://x.test/feed"},
            {"id": "y", "status": "ok", "feed_url": "https://y.test/feed"},
            {"id": "z", "status": "unreachable", "feed_url": None}]}))
        self.assertEqual(collect.load_probe_feeds(root), {"x": "https://x.test/feed"})
        self.assertEqual(collect.load_probe_feeds(Path(self.tmp.name) / "nope"), {})


if __name__ == "__main__":
    unittest.main()
