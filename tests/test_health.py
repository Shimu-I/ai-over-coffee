import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from aoc import db
from aoc.config import load_config
from aoc.delivery.mailer import MailSettings, SendResult
from aoc.monitoring import health

from helpers import ROOT

CFG = load_config(ROOT)
DHAKA = ZoneInfo("Asia/Dhaka")
NOW = datetime(2026, 12, 14, 3, 0, tzinfo=timezone.utc)          # 09:00 in Dhaka, after the edition was due
EARLY = datetime(2026, 12, 14, 0, 30, tzinfo=timezone.utc)       # 06:30 in Dhaka
SETTINGS = MailSettings.from_env({"AOC_SMTP_USER": "me@x.test", "AOC_SMTP_PASSWORD": "pw", "AOC_MAIL_TO": "me@x.test"})


def iso(dt):
    return dt.replace(microsecond=0).isoformat()


class HealthTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.conn = db.init_db(self.root / "t.db")
        self.addCleanup(self.conn.close)
        db.sync_sources(self.conn, [{"id": "lab", "name": "Lab Blog", "kind": "company", "feed_url": "https://x.test/f"}])
        self.cfg = load_config(ROOT)

    def run_ok(self, hours_ago, status="ok", source="lab"):
        t = iso(NOW - timedelta(hours=hours_ago))
        self.conn.execute("INSERT INTO collection_runs(source_id, started_at, finished_at, status) VALUES (?,?,?,?)",
                          (source, t, t, status))
        self.conn.commit()

    def edition(self, status, date="2026-12-14", built_hours_ago=1, err=None):
        self.conn.execute("INSERT INTO editions(edition_date,pdf_path,status,page_count,built_at,attempts,kind,story_count,last_error) "
                          "VALUES (?,?,?,?,?,0,'real',4,?)", (date, "x.pdf", status, 3, iso(NOW - timedelta(hours=built_hours_ago)), err))
        self.conn.commit()

    def check(self, now=NOW, **kw):
        return health.run_health(self.conn, self.cfg, self.root, now, **kw)

    def keys(self, report, level=None):
        return sorted(p.key for p in report.problems if level is None or p.level == level)


class CheckTests(HealthTestCase):
    def test_a_fresh_install_has_notes_but_no_alerts(self):
        rep = self.check()
        self.assertEqual(self.keys(rep, "alert"), ["edition_missing"])   # nothing built yet, and it is after 08:00
        self.assertIn("no_collection_yet", self.keys(rep, "warn"))

    def test_collection_freshness(self):
        self.run_ok(1)
        self.assertNotIn("collection_stale", self.keys(self.check()))
        self.run_ok(10)  # older run does not matter; the newest is 1h ago
        self.assertNotIn("collection_stale", self.keys(self.check()))
        self.conn.execute("DELETE FROM collection_runs"); self.run_ok(10)
        rep = self.check()
        self.assertIn("collection_stale", self.keys(rep, "alert"))
        self.assertIn("10 hours", [p for p in rep.problems if p.key == "collection_stale"][0].message)

    def test_error_runs_do_not_count_as_collection(self):
        self.run_ok(0.5, status="error")
        self.assertIn("no_collection_yet", self.keys(self.check()))

    def test_edition_alerts_only_after_the_grace_period(self):
        self.run_ok(1)
        self.assertNotIn("edition_missing", self.keys(self.check(EARLY + timedelta(minutes=89))))
        self.assertIn("edition_missing", self.keys(self.check(EARLY + timedelta(minutes=91)), "alert"))

    def test_built_but_unsent_and_old_unsent_editions(self):
        self.run_ok(1)
        self.edition("send_failed", err="SMTPServerDisconnected: down")
        self.edition("built", date="2026-12-13", built_hours_ago=26)
        rep = self.check()
        self.assertEqual(self.keys(rep, "alert"), ["edition_unsent", "edition_unsent_old"])
        self.assertIn("SMTPServerDisconnected", [p for p in rep.problems if p.key == "edition_unsent"][0].message)

    def test_a_sent_edition_is_healthy(self):
        self.run_ok(1)
        self.edition("sent")
        self.assertEqual(self.keys(self.check(), "alert"), [])

    def test_failing_and_silent_sources(self):
        self.run_ok(1)
        self.edition("sent")
        self.conn.execute("UPDATE sources SET consecutive_failures=4, last_error='HTTP 404' WHERE id='lab'")
        self.conn.commit()
        self.assertIn("sources_failing", self.keys(self.check(), "warn"))
        self.conn.execute("UPDATE sources SET consecutive_failures=0, last_ok_at=?, last_new_item_at=? WHERE id='lab'",
                          (iso(NOW - timedelta(hours=1)), iso(NOW - timedelta(days=20))))
        self.conn.execute("INSERT INTO collection_runs(source_id, started_at, finished_at, status) VALUES ('lab',?,?,'ok')",
                          (iso(NOW - timedelta(days=30)), iso(NOW - timedelta(days=30))))
        self.conn.commit()
        self.assertIn("sources_silent", self.keys(self.check(), "warn"))

    def test_a_new_source_is_not_called_silent(self):
        self.run_ok(1)
        self.conn.execute("UPDATE sources SET last_ok_at=? WHERE id='lab'", (iso(NOW - timedelta(hours=1)),))
        self.conn.commit()
        self.assertNotIn("sources_silent", self.keys(self.check()))

    def test_sources_without_a_feed_are_a_note_not_an_alert(self):
        db.sync_sources(self.conn, [{"id": "nofeed", "name": "No Feed Lab", "kind": "company", "feed_url": None}])
        rep = self.check()
        self.assertIn("sources_without_feed", self.keys(rep, "warn"))

    def test_a_pause_in_collection_is_reported_as_a_gap(self):
        for h in (40, 24, 23, 2, 1):      # 24h -> 23h fine; 23h -> 2h is a 21 hour hole
            self.run_ok(h)
        rep = self.check()
        gap = [p for p in rep.problems if p.key == "coverage_gap"]
        self.assertEqual(len(gap), 1)
        self.assertIn("21 hours", gap[0].message)
        self.assertEqual(gap[0].level, "warn")

    def test_old_gaps_are_forgotten(self):
        for h in [120] + list(range(100, 0, -5)):   # a 20 hour hole more than four days ago is history
            self.run_ok(h)
        self.assertNotIn("coverage_gap", self.keys(self.check()))

    def test_disk_space(self):
        self.run_ok(1); self.edition("sent")
        for free_mb, expected in ((100, ["disk_full"]), (1000, ["disk_low"]), (50_000, [])):
            usage = mock.Mock(free=free_mb * 1_000_000)
            with mock.patch("aoc.monitoring.health.shutil.disk_usage", return_value=usage):
                rep = self.check()
            self.assertEqual([k for k in self.keys(rep) if k.startswith("disk")], expected)

    def test_database_damage_is_an_alert(self):
        class Wrapper:
            def __init__(self, c): self.c = c
            def execute(self, sql, *a):
                if sql.startswith("PRAGMA quick_check"):
                    return mock.Mock(fetchone=lambda: ["*** in database main ***"])
                return self.c.execute(sql, *a)
        rep = health.run_health(Wrapper(self.conn), self.cfg, self.root, NOW)
        self.assertIn("database_damaged", self.keys(rep, "alert"))

    def test_scheduler_state(self):
        self.assertIn("scheduler_off", self.keys(self.check(scheduler_state="inactive"), "warn"))
        self.assertIn("scheduler_off", self.keys(self.check(scheduler_state="partial"), "warn"))
        for state in ("active", "unavailable", None):
            self.assertNotIn("scheduler_off", self.keys(self.check(scheduler_state=state)))

    def test_report_text(self):
        self.assertEqual(health.format_report(health.HealthReport(NOW)), "Everything looks healthy.")
        self.run_ok(10)
        text = health.format_report(self.check())
        self.assertIn("ALERT", text)
        self.assertIn("fix:", text)


class NotifyTests(HealthTestCase):
    def setUp(self):
        super().setUp()
        self.sent = []
        self.result = SendResult(True, 1)

        def fake(settings, msg, **kw):
            self.sent.append(msg)
            return self.result
        self.fake = fake

    def notify(self, report, now=NOW, settings=SETTINGS):
        return health.notify_if_needed(self.cfg, self.root, report, now=now, settings=settings, send_fn=self.fake)

    def alerting(self):
        self.run_ok(10)
        return self.check()

    def test_no_alerts_no_email(self):
        self.run_ok(1); self.edition("sent")
        self.assertEqual(self.notify(self.check()), "no alerts")
        self.assertEqual(self.sent, [])

    def test_alert_is_emailed_with_fixes_and_warnings(self):
        self.conn.execute("UPDATE sources SET consecutive_failures=5, last_error='HTTP 404' WHERE id='lab'")
        self.assertEqual(self.notify(self.alerting()), "alert email sent")
        msg = self.sent[0]
        self.assertEqual(msg["Subject"], "AI Over Coffee needs attention")
        body = msg.get_content()
        self.assertIn("No successful news collection", body)
        self.assertIn("Fix:", body)
        self.assertIn("Also worth a look", body)

    def test_the_same_problem_is_not_emailed_twice_in_a_day_but_again_after(self):
        self.notify(self.alerting())
        self.assertEqual(self.notify(self.alerting(), now=NOW + timedelta(hours=5)), "already alerted")
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.notify(self.alerting(), now=NOW + timedelta(hours=25)), "alert email sent")
        self.assertEqual(len(self.sent), 2)

    def test_a_new_kind_of_problem_alerts_immediately(self):
        self.notify(self.alerting())
        self.edition("built")
        rep = self.check(NOW + timedelta(hours=1))
        self.assertEqual(self.notify(rep, now=NOW + timedelta(hours=1)), "alert email sent")

    def test_recovery_resets_so_a_future_problem_alerts_again(self):
        self.notify(self.alerting())
        self.conn.execute("DELETE FROM collection_runs"); self.run_ok(1); self.edition("sent")
        self.assertEqual(self.notify(self.check()), "no alerts")
        self.assertFalse((self.root / "data" / "health_state.json").exists())
        self.conn.execute("DELETE FROM collection_runs"); self.run_ok(12)
        self.assertEqual(self.notify(self.check(), now=NOW + timedelta(hours=1)), "alert email sent")

    def test_email_not_set_up_is_reported_and_retried_next_time(self):
        rep = self.alerting()
        self.assertEqual(self.notify(rep, settings=MailSettings.from_env({})), "email not set up")
        self.assertEqual(self.notify(rep), "alert email sent")

    def test_a_failed_alert_email_is_retried_on_the_next_health_run(self):
        self.result = SendResult(False, 3, "SMTPServerDisconnected: down")
        self.assertTrue(self.notify(self.alerting()).startswith("alert email failed"))
        self.assertFalse((self.root / "data" / "health_state.json").exists())
        self.result = SendResult(True, 1)
        self.assertEqual(self.notify(self.alerting()), "alert email sent")

    def test_signature_depends_only_on_which_alerts(self):
        a = self.alerting()
        b = self.check(NOW + timedelta(minutes=5))
        self.assertEqual(health.signature(a), health.signature(b))
        self.edition("built")
        self.assertNotEqual(health.signature(a), health.signature(self.check()))


if __name__ == "__main__":
    unittest.main()
