import contextlib
import io
import os
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from aoc import cli, db
from aoc.config import db_path, load_config
from aoc.delivery.mailer import SendResult

from helpers import make_root


def feed():
    now = datetime.now(timezone.utc)
    items = [("Acme Labs releases open-weights reasoning model Orion", "https://news.test/orion",
              "Acme Labs released Orion today. It is open-weights.", 3)]
    body = "".join(f"<item><title>{t}</title><link>{u}</link><description>{d}</description>"
                   f"<pubDate>{format_datetime(now - timedelta(hours=h))}</pubDate></item>" for t, u, d, h in items)
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>f</title>{body}</channel></rss>'.encode()


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        body = feed()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def log_message(self, *a):
        pass


class JobsTestCase(unittest.TestCase):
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
        self.addCleanup(self.tmp.cleanup)
        self.root = make_root(Path(self.tmp.name))
        (self.root / "scripts").mkdir()
        (self.root / "scripts" / "aoc").write_text("#!/bin/bash\n")
        (self.root / "config" / "sources.yaml").write_text(
            f"sources:\n  - {{id: lab, name: 'Lab Blog', kind: company, reliability: 5, feed_url: '{self.base}/lab.xml'}}\n")
        env = {"AOC_HOME": str(self.root), "AOC_ENV_FILE": str(self.root / "secrets.env"), "HOME": str(self.root / "home"),
               "AOC_SMTP_USER": "me@example.com", "AOC_SMTP_PASSWORD": "secretsecret", "AOC_MAIL_TO": "me@example.com"}
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.close_logs)
        self.sent = []

        def fake_send(settings, msg, **kw):
            self.sent.append(msg)
            return SendResult(True, 1)
        for target in ("aoc.delivery.deliver.send_email", "aoc.monitoring.health.send_email"):
            patcher = mock.patch(target, fake_send)
            patcher.start()
            self.addCleanup(patcher.stop)

    def close_logs(self):
        import logging
        logger = logging.getLogger("aoc")
        for h in list(logger.handlers):
            logger.removeHandler(h)
            h.close()

    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(list(argv))
        return code, out.getvalue()


class JobCommandTests(JobsTestCase):
    def test_daily_runs_the_whole_morning_job_and_logs_it(self):
        code, out = self.run_cli("daily")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.sent), 1)
        self.assertIn("Done.", out)
        log = (self.root / "logs" / "aoc.log").read_text()
        self.assertIn("daily run started", log)
        self.assertIn("daily run finished (exit 0)", log)

    def test_daily_twice_is_harmless(self):
        self.run_cli("daily")
        code, _ = self.run_cli("daily")
        self.assertEqual(code, 0)
        self.assertEqual(len(self.sent), 1)

    def test_daily_exit_code_says_when_a_human_is_needed(self):
        for k in ("AOC_SMTP_USER", "AOC_SMTP_PASSWORD", "AOC_MAIL_TO"):
            os.environ.pop(k)
        code, out = self.run_cli("daily")
        self.assertEqual(code, 3)
        self.assertIn("Needs your attention", out)

    def test_tick_collects_without_building_an_edition_early_in_the_morning(self):
        from aoc import runner
        early = datetime(2026, 12, 14, 0, 0, tzinfo=timezone.utc)      # 06:00 in Dhaka
        with mock.patch.object(runner, "datetime") as dt:
            dt.now.return_value = early
            dt.combine = datetime.combine
            code, out = self.run_cli("tick")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.sent, [])

    def test_a_second_job_is_turned_away_while_one_is_running(self):
        from aoc.runner import run_lock
        with run_lock(self.root) as got:
            self.assertTrue(got)
            code, out = self.run_cli("daily")
        self.assertEqual(code, 0)
        self.assertIn("Another AI Over Coffee job is running", out)
        self.assertEqual(self.sent, [])

    def test_housekeeping_command(self):
        code, out = self.run_cli("housekeeping")
        self.assertEqual(code, 0)
        self.assertIn("freed", out)


class HealthCommandTests(JobsTestCase):
    def test_health_on_a_fresh_install_has_notes_and_exits_clean_or_alerts_by_time_of_day(self):
        code, out = self.run_cli("health")
        self.assertIn("Health check", out)
        self.assertIn(code, (0, 2))

    def test_health_alerts_exit_2_and_notify_emails_once(self):
        conn = db.init_db(db_path(load_config(self.root), self.root))
        db.sync_sources(conn, [{"id": "lab", "name": "Lab Blog", "kind": "company", "feed_url": "https://x.test/f"}])
        old = (datetime.now(timezone.utc) - timedelta(hours=12)).replace(microsecond=0).isoformat()
        conn.execute("INSERT INTO collection_runs(source_id, started_at, finished_at, status) VALUES ('lab',?,?,'ok')", (old, old))
        conn.commit(); conn.close()
        code, out = self.run_cli("health", "--notify")
        self.assertEqual(code, 2)
        self.assertIn("ALERT", out)
        self.assertIn("alert email sent", out)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0]["Subject"], "AI Over Coffee needs attention")
        code, out = self.run_cli("health", "--notify")
        self.assertIn("already alerted", out)
        self.assertEqual(len(self.sent), 1)

    def test_health_is_quiet_when_all_is_well(self):
        from aoc.monitoring.health import HealthReport
        with mock.patch("aoc.monitoring.health.run_health", return_value=HealthReport(datetime.now(timezone.utc))):
            code, out = self.run_cli("health", "--notify")
        self.assertEqual(code, 0)
        self.assertIn("Everything looks healthy", out)
        self.assertEqual(self.sent, [])


class ScheduleCommandTests(JobsTestCase):
    def test_install_dry_run_shows_the_units_and_changes_nothing(self):
        code, out = self.run_cli("schedule", "install", "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("aoc-daily.timer", out)
        self.assertIn("Persistent=true", out)
        self.assertIn("OnCalendar=*-*-* 06:30:00 Asia/Dhaka", out)
        self.assertIn("nothing was written", out)
        self.assertFalse((self.root / "home" / ".config" / "systemd").exists())

    def test_status_when_systemd_is_unavailable(self):
        with mock.patch("aoc.scheduler.timers_state", return_value="unavailable"):
            code, out = self.run_cli("schedule", "status")
        self.assertEqual(code, 1)
        self.assertIn("not available", out)

    def test_status_table_and_linger_hint(self):
        rows = [{"job": j, "enabled": "enabled", "active": "active", "next": "Tue 06:30", "last_trigger": "Mon 06:30",
                 "last_result": "success", "last_exit": "0"} for j in ("tick", "daily", "health")]
        with mock.patch("aoc.scheduler.timers_state", return_value="active"), \
             mock.patch("aoc.scheduler.status", return_value=rows), \
             mock.patch("aoc.scheduler.linger_enabled", return_value=False):
            code, out = self.run_cli("schedule", "status")
        self.assertEqual(code, 0)
        self.assertIn("daily", out)
        self.assertIn("loginctl enable-linger", out)

    def test_doctor_reports_the_schedule(self):
        with mock.patch("aoc.scheduler.timers_state", return_value="inactive"):
            code, out = self.run_cli("doctor")
        self.assertIn("Schedule: the automatic morning schedule is not switched on", out)
        self.assertIn("scripts/aoc schedule install", out)
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
