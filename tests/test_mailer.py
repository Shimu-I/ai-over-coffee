import smtplib
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from aoc import db
from aoc.config import load_config
from aoc.delivery.template import html_body
from aoc.delivery import deliver, mailer
from aoc.delivery.mailer import MailSettings

from helpers import ROOT

CFG = load_config(ROOT)
ENV = {"AOC_SMTP_USER": "me@example.com", "AOC_SMTP_PASSWORD": "abcd efgh ijkl mnop",
       "AOC_MAIL_TO": "a@example.com; b@example.com"}


def settings():
    return MailSettings.from_env(ENV)


class FakeServer:
    def __init__(self, log, fail_send=None, fail_quit=False, fail_login=None):
        self.log, self.fail_send, self.fail_quit, self.fail_login = log, fail_send, fail_quit, fail_login

    def login(self, user, pw):
        self.log.append(("login", user, pw))
        if self.fail_login:
            raise self.fail_login

    def send_message(self, msg):
        self.log.append(("send", msg["Subject"], msg["To"]))
        if self.fail_send:
            raise self.fail_send

    def quit(self):
        self.log.append(("quit",))
        if self.fail_quit:
            raise smtplib.SMTPServerDisconnected("bye failed")

    def close(self):
        self.log.append(("close",))


def script(log, *behaviours):
    """connect_fn that yields one scripted server per attempt (an Exception means connect fails)."""
    it = iter(behaviours)

    def connect(_settings):
        b = next(it)
        if isinstance(b, Exception):
            raise b
        return FakeServer(log, **b)
    return connect


def msg(tmp):
    pdf = Path(tmp) / "AI-Over-Coffee-2026-11-25.pdf"
    pdf.write_bytes(b"%PDF-1.4 fake pdf bytes " * 100)
    return mailer.build_message(settings(), pdf, "Subject here", "Body here")


class SettingsTests(unittest.TestCase):
    def test_app_password_spaces_and_recipient_lists(self):
        s = settings()
        self.assertEqual(s.password, "abcdefghijklmnop")
        self.assertEqual(s.recipients, ["a@example.com", "b@example.com"])
        self.assertEqual((s.host, s.port, s.sender), ("smtp.gmail.com", 587, "me@example.com"))
        self.assertEqual(s.missing(), [])

    def test_missing_is_reported_by_name_without_values(self):
        self.assertEqual(MailSettings.from_env({}).missing(), ["AOC_SMTP_USER", "AOC_SMTP_PASSWORD", "AOC_MAIL_TO"])
        self.assertIn("AOC_SMTP_PORT (not a number)", MailSettings.from_env({**ENV, "AOC_SMTP_PORT": "abc"}).missing())


class SendTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.m = msg(self.tmp.name)
        self.log, self.sleeps = [], []

    def send(self, *behaviours, retries=3):
        return mailer.send_email(settings(), self.m, retries=retries, delays=(10, 30),
                                 sleep=self.sleeps.append, connect_fn=script(self.log, *behaviours))

    def test_message_has_pdf_attachment_and_headers(self):
        self.assertEqual(self.m["To"], "a@example.com, b@example.com")
        self.assertEqual(self.m["From"], "AI Over Coffee <me@example.com>")
        att = [p for p in self.m.iter_attachments()]
        self.assertEqual(len(att), 1)
        self.assertEqual(att[0].get_content_type(), "application/pdf")
        self.assertEqual(att[0].get_filename(), "AI-Over-Coffee-2026-11-25.pdf")
        self.assertTrue(att[0].get_content().startswith(b"%PDF"))

    def test_success_first_time(self):
        r = self.send({})
        self.assertEqual((r.ok, r.attempts), (True, 1))
        self.assertEqual([e[0] for e in self.log], ["login", "send", "quit"])
        self.assertEqual(self.log[0][2], "abcdefghijklmnop")

    def test_temporary_failures_are_retried_with_backoff(self):
        r = self.send(smtplib.SMTPServerDisconnected("dropped"), TimeoutError("slow"), {})
        self.assertEqual((r.ok, r.attempts), (True, 3))
        self.assertEqual(self.sleeps, [10, 30])
        self.assertEqual(sum(1 for e in self.log if e[0] == "send"), 1)

    def test_4xx_is_retried_5xx_is_not(self):
        r = self.send({"fail_send": smtplib.SMTPResponseException(451, b"try later")}, {})
        self.assertTrue(r.ok)
        self.log.clear()
        r = self.send({"fail_send": smtplib.SMTPResponseException(550, b"no such user")}, {})
        self.assertEqual((r.ok, r.attempts, r.permanent), (False, 1, True))

    def test_bad_login_stops_at_once_with_a_helpful_message(self):
        r = self.send({"fail_login": smtplib.SMTPAuthenticationError(535, b"bad")}, {})
        self.assertEqual((r.ok, r.attempts, r.permanent), (False, 1, True))
        self.assertIn("App Password", r.error)
        self.assertEqual(self.sleeps, [])

    def test_gives_up_after_the_configured_attempts(self):
        r = self.send(*[smtplib.SMTPServerDisconnected("x")] * 3, retries=3)
        self.assertEqual((r.ok, r.attempts, r.permanent), (False, 3, False))

    def test_failing_goodbye_after_acceptance_never_causes_a_resend(self):
        r = self.send({"fail_quit": True}, {})
        self.assertEqual((r.ok, r.attempts), (True, 1))
        self.assertEqual(sum(1 for e in self.log if e[0] == "send"), 1)


class DeliverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn = db.init_db(Path(self.tmp.name) / "t.db")
        self.addCleanup(self.conn.close)
        self.pdf = Path(self.tmp.name) / "e.pdf"
        self.pdf.write_bytes(b"%PDF-1.4 " + b"x" * 3000)
        self.log = []

    def add_edition(self, key="2026-11-25", kind="real", status="built", hours_ago=1, pdf=True):
        built = (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).replace(microsecond=0).isoformat()
        self.conn.execute("INSERT INTO editions(edition_date,pdf_path,status,page_count,built_at,attempts,kind,story_count) "
                          "VALUES (?,?,?,?,?,0,?,3)", (key, str(self.pdf) if pdf else None, status, 3, built, kind))
        self.conn.commit()

    def send(self, key="2026-11-25", *behaviours, **kw):
        return deliver.deliver_edition(self.conn, CFG, key, settings=settings(), sleep=lambda s: None,
                                       connect_fn=script(self.log, *(behaviours or ({},))), **kw)

    def status(self, key="2026-11-25"):
        return self.conn.execute("SELECT status, attempts, last_error FROM editions WHERE edition_date=?", (key,)).fetchone()

    def test_sent_once_and_recorded(self):
        self.add_edition()
        r = self.send()
        self.assertEqual(r.status, "sent")
        self.assertEqual(self.status()["status"], "sent")
        row = self.conn.execute("SELECT ok FROM delivery_log").fetchall()
        self.assertEqual([x["ok"] for x in row], [1])

    def test_never_sends_the_same_edition_twice(self):
        self.add_edition()
        self.send()
        sends_before = sum(1 for e in self.log if e[0] == "send")
        again = self.send()
        self.assertEqual(again.status, "skipped")
        self.assertEqual(sum(1 for e in self.log if e[0] == "send"), sends_before)
        forced = self.send(force=True)
        self.assertEqual(forced.status, "sent")

    def test_failure_keeps_pdf_records_error_and_can_be_retried_later(self):
        self.add_edition()
        r = self.send("2026-11-25", *[smtplib.SMTPServerDisconnected("down")] * 3)
        self.assertEqual(r.status, "failed")
        self.assertTrue(self.pdf.exists())
        st = self.status()
        self.assertEqual(st["status"], "send_failed")
        self.assertIn("SMTPServerDisconnected", st["last_error"])
        self.assertEqual(st["attempts"], 3)
        later = self.send()
        self.assertEqual(later.status, "sent")

    def test_missing_settings_block_politely_without_connecting(self):
        self.add_edition()
        r = deliver.deliver_edition(self.conn, CFG, "2026-11-25", settings=MailSettings.from_env({}),
                                    connect_fn=lambda s: self.fail("must not connect"))
        self.assertEqual(r.status, "blocked")
        self.assertIn("scripts/aoc setup", r.message)
        self.assertEqual(self.status()["status"], "built")

    def test_missing_pdf_is_reported(self):
        self.add_edition(pdf=False)
        self.assertEqual(self.send().status, "failed")
        self.assertEqual(self.send("nope").status, "failed")

    def test_retry_unsent_sends_only_recent_real_unsent_editions(self):
        self.add_edition("2026-11-25", status="send_failed")
        self.add_edition("2026-11-24", status="built")
        self.add_edition("2026-11-23", status="sent")
        self.add_edition("2026-11-10", status="built", hours_ago=24 * 15)       # too old
        self.add_edition("sample-20261125-010101", kind="sample", status="built")
        results = deliver.retry_unsent(self.conn, CFG, settings=settings(), sleep=lambda s: None,
                                       connect_fn=script(self.log, {}, {}))
        self.assertEqual(sorted(r.key for r in results), ["2026-11-24", "2026-11-25"])
        self.assertTrue(all(r.status == "sent" for r in results))

    def test_subjects(self):
        self.assertEqual(deliver._subject(CFG, "2026-11-25", "real"), "AI Over Coffee: 2026-11-25")
        self.assertEqual(deliver._subject(CFG, "2026-11-25", "real", "News. Why?"), "AI Over Coffee: News. Why?")
        self.assertIn("SAMPLE", deliver._subject(CFG, "sample-x", "sample"))
        self.assertIn("preview", deliver._subject(CFG, "preview-x", "preview"))


class TemplateTests(unittest.TestCase):
    DIGEST = {"date": "Wednesday, 30 December 2026", "issue": 3, "serial": "No. 3",
              "headlines": [{"title": "<b>Bold</b> & co", "source": "Lab", "url": "https://x.test/?a=1&b=2", "summary": "It <i>works</i>."},
                            {"title": "Second", "source": "Press", "url": "javascript:alert(1)", "summary": ""}],
              "concept": {"name": "Agents", "what": "A loop."}, "question": {"text": "What next?", "about": "Second"}}

    def test_feed_text_is_escaped_and_only_web_links_survive(self):
        html = html_body(self.DIGEST, "real", "AI Over Coffee", "tagline")
        self.assertIn("&lt;b&gt;Bold&lt;/b&gt; &amp; co", html)
        self.assertNotIn("<i>works", html)
        self.assertNotIn("javascript:", html)
        self.assertNotIn("<img", html)
        for needle in ("No. 3", "Agents", "What next?", "attached as a PDF"):
            self.assertIn(needle, html)

    def test_a_reminder_shows_only_on_its_days(self):
        from aoc.config import load_config
        from aoc.delivery.deliver import default_body, reminders_for
        cfg = load_config(ROOT)
        for day in ("2027-12-11", "2027-12-21"):
            notes = reminders_for(cfg, day)
            self.assertEqual(len(notes), 1, day)
            html = html_body(self.DIGEST, "real", "AI Over Coffee", "tagline", reminders=notes)
            self.assertIn("expires on 31 December 2027", html)
            self.assertIn("docs/MORNING-KEY.md", html)
            self.assertIn("REMINDER: The GitHub key", default_body("real", reminders=notes))
        self.assertEqual(reminders_for(cfg, "2027-12-12"), [])
        self.assertNotIn("Reminder", html_body(self.DIGEST, "real", "AI Over Coffee", "tagline"))
        self.assertEqual(reminders_for({"reminders": [{"text": "no days"}, "nonsense"]}, "2027-12-11"), [])

    def test_the_photo_travels_inside_the_email(self):
        html = html_body(self.DIGEST, "real", "AI Over Coffee", "tagline", photo=f"cid:{mailer.PHOTO_ID}")
        self.assertIn('src="cid:front-page"', html)
        self.assertNotIn('src="http', html)                       # nothing is loaded from a server
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "a.pdf"
            pdf.write_bytes(b"%PDF-1.4 x")
            msg = mailer.build_message(settings(), pdf, "S", "B", html, b"jpeg bytes")
        self.assertEqual([a.get_filename() for a in msg.iter_attachments()], ["a.pdf"])
        (img,) = [p for p in msg.walk() if p.get_content_type() == "image/jpeg"]
        self.assertEqual((img["Content-ID"], img.get_content_disposition()), ("<front-page>", "inline"))
        self.assertIn("cid:front-page", msg.get_body(("html",)).get_content())
        self.assertEqual(msg.get_body(("plain",)).get_content().strip(), "B")

    def test_banner_is_a_picture_and_optional(self):
        self.assertTrue(deliver._banner(CFG, "01").startswith(b"\xff\xd8"))
        self.assertEqual(deliver._banner(CFG, "no such photo"), b"")

    def test_quiet_day_email(self):
        html = html_body({**self.DIGEST, "headlines": []}, "real", "AI Over Coffee", "tagline")
        self.assertIn("A quiet news day.", html)


if __name__ == "__main__":
    unittest.main()
