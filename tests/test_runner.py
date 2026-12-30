import os
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from aoc import db, runner
from aoc.config import db_path, load_config, load_sources
from aoc.delivery.mailer import SendResult
from aoc.editorial.pipeline import BuildError

from helpers import make_root

DHAKA = ZoneInfo("Asia/Dhaka")
ENV = {"AOC_SMTP_USER": "me@example.com", "AOC_SMTP_PASSWORD": "secretsecret", "AOC_MAIL_TO": "me@example.com"}


def feed():
    now = datetime.now(timezone.utc)
    items = [("Acme Labs releases open-weights reasoning model Orion", "https://news.test/orion",
              "Acme Labs released Orion today. It is open-weights.", 3),
             ("Globex unveils new inference chip for data centers", "https://news.test/chip",
              "Globex unveiled a chip aimed at inference. It ships soon.", 5)]
    body = "".join(f"<item><title>{t}</title><link>{u}</link><description>{d}</description>"
                   f"<pubDate>{format_datetime(now - timedelta(hours=h))}</pubDate></item>" for t, u, d, h in items)
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>f</title>{body}</channel></rss>'.encode()


class H(BaseHTTPRequestHandler):
    healthy = True

    def do_GET(self):
        if not H.healthy or self.path != "/lab.xml":
            self.send_response(500); self.end_headers(); return
        body = feed()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def log_message(self, *a):
        pass


def local_today_at(hour, minute):
    d = datetime.now(DHAKA).date()
    return datetime(d.year, d.month, d.day, hour, minute, tzinfo=DHAKA).astimezone(timezone.utc)


class RunnerTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close()

    def setUp(self):
        H.healthy = True
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = make_root(Path(self.tmp.name))
        (self.root / "config" / "sources.yaml").write_text(
            f"sources:\n  - {{id: lab, name: 'Lab Blog', kind: company, reliability: 5, feed_url: '{self.base}/lab.xml'}}\n")
        self.cfg = load_config(self.root)
        self.conn = db.init_db(db_path(self.cfg, self.root))
        self.addCleanup(self.conn.close)
        db.sync_sources(self.conn, load_sources(self.root))
        p = mock.patch.dict(os.environ, ENV)
        p.start()
        self.addCleanup(p.stop)
        for k in [k for k in os.environ if k.startswith("AOC_") and k not in ENV]:
            del os.environ[k]
        self.sent = []
        self.result = SendResult(True, 1)

        def fake_send(settings, msg, **kw):
            self.sent.append(msg)
            return self.result
        p2 = mock.patch("aoc.delivery.deliver.send_email", fake_send)
        p2.start()
        self.addCleanup(p2.stop)

    def edition_row(self):
        return self.conn.execute("SELECT status, story_count FROM editions WHERE kind='real'").fetchone()


class DailyTests(RunnerTestCase):
    def test_success_builds_sends_and_tidies(self):
        rep = runner.run_daily(self.conn, self.cfg, self.root)
        self.assertEqual(rep.exit_code, 0, rep.lines)
        self.assertEqual(self.edition_row()["status"], "sent")
        self.assertEqual(len(self.sent), 1)
        self.assertTrue(any("housekeeping" in l for l in rep.lines))

    def test_running_again_the_same_day_sends_nothing_new(self):
        runner.run_daily(self.conn, self.cfg, self.root)
        rep = runner.run_daily(self.conn, self.cfg, self.root)
        self.assertEqual(rep.exit_code, 0)
        self.assertEqual(len(self.sent), 1)

    def test_every_source_failing_means_no_stale_edition_and_try_again_soon(self):
        H.healthy = False
        rep = runner.run_daily(self.conn, self.cfg, self.root)
        self.assertEqual(rep.exit_code, runner.TEMPORARY)
        self.assertIsNone(self.edition_row())
        self.assertEqual(self.sent, [])

    def test_temporary_send_failure_keeps_the_pdf_and_the_next_run_delivers_it(self):
        self.result = SendResult(False, 3, "SMTPServerDisconnected: down", permanent=False)
        rep = runner.run_daily(self.conn, self.cfg, self.root)
        self.assertEqual(rep.exit_code, runner.TEMPORARY)
        self.assertEqual(self.edition_row()["status"], "send_failed")
        self.result = SendResult(True, 1)
        rep = runner.run_daily(self.conn, self.cfg, self.root)
        self.assertEqual(rep.exit_code, 0)
        self.assertEqual(self.edition_row()["status"], "sent")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM editions WHERE kind='real'").fetchone()[0], 1)

    def test_rejected_login_needs_a_human_and_is_not_retried_blindly(self):
        self.result = SendResult(False, 1, "Login rejected", permanent=True)
        self.assertEqual(runner.run_daily(self.conn, self.cfg, self.root).exit_code, runner.NEEDS_HUMAN)

    def test_email_not_set_up_needs_a_human_but_the_edition_is_kept(self):
        for k in ENV:
            os.environ.pop(k, None)
        rep = runner.run_daily(self.conn, self.cfg, self.root)
        self.assertEqual(rep.exit_code, runner.NEEDS_HUMAN)
        self.assertEqual(self.edition_row()["status"], "built")

    def test_a_build_failure_needs_a_human(self):
        with mock.patch.object(runner, "build_edition", side_effect=BuildError("cannot fit")):
            rep = runner.run_daily(self.conn, self.cfg, self.root)
        self.assertEqual(rep.exit_code, runner.NEEDS_HUMAN)
        self.assertTrue(any("cannot fit" in l for l in rep.lines))


class TickTests(RunnerTestCase):
    def test_edition_due_window(self):
        for hour, minute, expected in ((6, 29, False), (6, 30, True), (12, 0, True), (20, 29, True), (20, 31, False)):
            self.assertEqual(runner.edition_due(self.conn, self.cfg, local_today_at(hour, minute)), expected, (hour, minute))

    def test_not_due_means_collect_and_send_leftovers_only(self):
        rep = runner.run_tick(self.conn, self.cfg, self.root, now=local_today_at(3, 0))
        self.assertEqual(rep.exit_code, 0, rep.lines)
        self.assertIsNone(self.edition_row())
        self.assertGreater(self.conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0], 0)

    def test_overdue_edition_is_caught_up_by_the_next_tick(self):
        rep = runner.run_tick(self.conn, self.cfg, self.root, now=local_today_at(7, 7))
        self.assertEqual(rep.exit_code, 0, rep.lines)
        self.assertTrue(any("overdue" in l for l in rep.lines))
        self.assertEqual(self.edition_row()["status"], "sent")
        self.assertEqual(len(self.sent), 1)

    def test_a_late_tick_does_not_send_twice(self):
        runner.run_tick(self.conn, self.cfg, self.root, now=local_today_at(7, 7))
        runner.run_tick(self.conn, self.cfg, self.root, now=local_today_at(8, 7))
        self.assertEqual(len(self.sent), 1)

    def test_far_too_late_is_left_to_the_health_alert(self):
        rep = runner.run_tick(self.conn, self.cfg, self.root, now=local_today_at(22, 7))
        self.assertIsNone(self.edition_row())

    def test_tick_delivers_an_edition_that_failed_earlier(self):
        self.result = SendResult(False, 3, "SMTPServerDisconnected: down")
        runner.run_daily(self.conn, self.cfg, self.root)
        self.result = SendResult(True, 1)
        rep = runner.run_tick(self.conn, self.cfg, self.root, now=local_today_at(3, 0))
        self.assertEqual(rep.exit_code, 0, rep.lines)
        self.assertEqual(self.edition_row()["status"], "sent")


class LockTests(unittest.TestCase):
    def test_second_run_is_turned_away_while_the_first_holds_the_lock(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with runner.run_lock(root) as first:
                self.assertTrue(first)
                with runner.run_lock(root) as second:
                    self.assertFalse(second)
            with runner.run_lock(root) as again:          # released afterwards
                self.assertTrue(again)


if __name__ == "__main__":
    unittest.main()
