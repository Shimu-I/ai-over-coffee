import contextlib
import io
import os
import stat
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from pypdf import PdfReader

from aoc import cli, db
from aoc.config import db_path, load_config
from aoc.delivery.mailer import SendResult

from helpers import make_root


def feed(items):
    now = datetime.now(timezone.utc)
    body = "".join(
        f"<item><title>{t}</title><link>{u}</link><description>{d}</description>"
        f"<pubDate>{format_datetime(now - timedelta(hours=h))}</pubDate></item>" for t, u, d, h in items)
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>f</title>{body}</channel></rss>'.encode()


FEEDS = {
    "/lab.xml": feed([
        ("Acme Labs releases open-weights reasoning model Orion", "https://news.test/orion",
         "Acme Labs released Orion today. It is open-weights and built for reasoning.", 3),
        ("Globex unveils new inference chip for data centers", "https://news.test/chip",
         "Globex unveiled a chip aimed at inference. It ships next quarter.", 5),
        ("Join our webinar about the new model release", "https://news.test/webinar", "Register now.", 2),
    ]),
    "/papers.xml": feed([
        ("Scaling laws for sparse mixture models trained on limited data", "https://arxiv.org/abs/2601.00001",
         "arXiv:2601.00001v1 Announce Type: new Abstract: We study scaling of sparse models. Results are promising.", 6),
    ]),
}


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        body = FEEDS.get(self.path)
        if body is None:
            self.send_response(404); self.end_headers(); return
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def log_message(self, *a):
        pass


class CliTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = make_root(Path(self.tmp.name))
        env = {"AOC_HOME": str(self.root), "AOC_ENV_FILE": str(self.root / "secrets.env"),
               "HOME": str(self.root / "home")}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        for k in [k for k in os.environ if k.startswith("AOC_") and k not in env]:
            del os.environ[k]

    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(list(argv))
        return code, out.getvalue()

    def write_secrets(self, **extra):
        values = {"AOC_SMTP_USER": "me@example.com", "AOC_SMTP_PASSWORD": "secretsecretsecret",
                  "AOC_MAIL_TO": "me@example.com", **extra}
        path = self.root / "secrets.env"
        path.write_text("".join(f"{k}={v}\n" for k, v in values.items()))
        path.chmod(0o600)


class BasicTests(CliTestCase):
    def test_init_db_status_and_patches(self):
        code, out = self.run_cli("init-db")
        self.assertEqual(code, 0)
        self.assertIn("Database ready", out)
        code, out = self.run_cli("status")
        self.assertEqual(code, 0)
        self.assertIn("sources", out)
        self.assertIn("none yet", out)
        code, out = self.run_cli("patches")
        self.assertEqual(code, 0)

    def test_sample_builds_a_pdf_without_any_setup(self):
        code, out = self.run_cli("sample")
        self.assertEqual(code, 0, out)
        self.assertIn("3 pages", out)
        pdfs = list((self.root / "output").glob("SAMPLE-*.pdf"))
        self.assertEqual(len(pdfs), 1)
        self.assertEqual(len(PdfReader(str(pdfs[0])).pages), 3)

    def test_sample_send_without_setup_explains_what_to_do_and_keeps_the_pdf(self):
        code, out = self.run_cli("sample", "--send")
        self.assertEqual(code, 1)
        self.assertIn("scripts/aoc setup", out)
        self.assertTrue(list((self.root / "output").glob("SAMPLE-*.pdf")))

    def test_quiz_is_interactive_and_scores(self):
        answers = iter(["", "y", "", "n", "", "y"])
        with mock.patch("builtins.input", lambda prompt="": next(answers)):
            code, out = self.run_cli("quiz", "-n", "3")
        self.assertEqual(code, 0)
        self.assertIn("Score: 2/3", out)
        self.assertEqual(out.count("Answer:"), 3)


class SetupTests(CliTestCase):
    def test_setup_saves_privately_and_never_prints_the_password(self):
        answers = iter(["me@example.com", "me@example.com"])
        with mock.patch("builtins.input", lambda prompt="": next(answers)), \
             mock.patch("getpass.getpass", return_value="abcd efgh ijkl mnop"):
            code, out = self.run_cli("setup")
        self.assertEqual(code, 0)
        path = self.root / "secrets.env"
        text = path.read_text()
        self.assertIn("AOC_SMTP_PASSWORD=abcdefghijklmnop", text)      # spaces from Google's display removed
        self.assertIn("AOC_MAIL_TO=me@example.com", text)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertNotIn("abcdefghijklmnop", out)
        self.assertNotIn("abcd efgh", out)

    def test_setup_again_keeps_the_saved_password_and_other_lines(self):
        self.write_secrets()
        with open(self.root / "secrets.env", "a") as fh:
            fh.write("# my own note\nAOC_CONTACT=me@example.com\n")
        with mock.patch("getpass.getpass", return_value=""):
            code, _ = self.run_cli("setup", "--recipient", "new@example.com", "--user", "sender@example.com")
        self.assertEqual(code, 0)
        text = (self.root / "secrets.env").read_text()
        self.assertIn("AOC_MAIL_TO=new@example.com", text)
        self.assertIn("AOC_SMTP_USER=sender@example.com", text)
        self.assertIn("AOC_SMTP_PASSWORD=secretsecretsecret", text)
        self.assertIn("# my own note", text)
        self.assertIn("AOC_CONTACT=me@example.com", text)
        self.assertEqual(text.count("AOC_MAIL_TO="), 1)

    def test_setup_with_missing_password_saves_nothing(self):
        with mock.patch("getpass.getpass", return_value=""):
            code, out = self.run_cli("setup", "--recipient", "a@example.com", "--user", "a@example.com")
        self.assertEqual(code, 1)
        self.assertFalse((self.root / "secrets.env").exists())
        self.assertIn("Nothing was saved", out)


class DoctorTests(CliTestCase):
    def test_doctor_before_setup_is_ready_for_samples_but_suggests_setup(self):
        code, out = self.run_cli("doctor")
        self.assertEqual(code, 0, out)
        self.assertIn("PDF self-test: 3 pages", out)
        self.assertIn("scripts/aoc setup", out)

    def test_doctor_after_setup_reports_private_email_settings(self):
        self.write_secrets()
        code, out = self.run_cli("doctor")
        self.assertEqual(code, 0, out)
        self.assertIn("Email settings: complete, stored privately", out)

    def test_doctor_warns_when_secrets_are_world_readable(self):
        self.write_secrets()
        (self.root / "secrets.env").chmod(0o644)
        code, out = self.run_cli("doctor")
        self.assertIn("readable by other users", out)

    def test_doctor_fails_loudly_on_broken_config(self):
        (self.root / "config" / "sources.yaml").write_text("sources: not-a-list\n")
        code, out = self.run_cli("doctor")
        self.assertEqual(code, 1)
        self.assertIn("Config and content", out)


class EndToEndTests(CliTestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close()

    def test_brew_collects_builds_sends_once_and_never_twice(self):
        (self.root / "config" / "sources.yaml").write_text(
            "sources:\n"
            f"  - {{id: lab, name: 'Lab Blog', kind: company, reliability: 5, feed_url: '{self.base}/lab.xml'}}\n"
            f"  - {{id: papers, name: 'Paper Feed', kind: research, reliability: 4, feed_url: '{self.base}/papers.xml'}}\n"
            "  - {id: nofeed, name: 'No Feed Lab', kind: company, reliability: 5, feed_url: null}\n")
        self.write_secrets()
        sent = []

        def fake_send(settings, msg, **kw):
            sent.append(msg)
            return SendResult(True, 1)

        with mock.patch("aoc.delivery.deliver.send_email", fake_send):
            code, out = self.run_cli("brew", "--send")
            self.assertEqual(code, 0, out)
            self.assertIn("new articles from 3 sources", out)
            self.assertIn("no feed configured", out)
            self.assertIn("Brewed real edition: 3 pages", out)
            self.assertIn("Sent to me@example.com", out)

            self.assertEqual(len(sent), 1)
            msg = sent[0]
            self.assertTrue(msg["Subject"].startswith("AI Over Coffee - "))
            (att,) = list(msg.iter_attachments())
            self.assertEqual(att.get_content_type(), "application/pdf")
            body = msg.get_body(("plain",)).get_content()
            self.assertIn("Acme Labs releases open-weights reasoning model Orion", body)

            pdf = next((self.root / "output").glob("AI-Over-Coffee-*.pdf"))
            text = " ".join(" ".join((p.extract_text() or "").split()) for p in PdfReader(str(pdf)).pages)
            self.assertIn("Acme Labs releases open-weights reasoning model Orion", text)
            self.assertIn("Globex unveils new inference chip", text)
            self.assertIn("Scaling laws for sparse mixture models", text)     # research radar
            self.assertNotIn("webinar", text)                                 # promotional item is filtered out
            self.assertIn("We study scaling of sparse models.", text)         # arXiv boilerplate removed

            conn = db.init_db(db_path(load_config(self.root), self.root))
            row = conn.execute("SELECT status, kind, page_count, sent_at FROM editions").fetchone()
            self.assertEqual((row["status"], row["kind"], row["page_count"]), ("sent", "real", 3))
            self.assertIsNotNone(row["sent_at"])
            conn.close()

            code, out = self.run_cli("brew", "--send")                         # same day, run again
            self.assertEqual(code, 0, out)
            self.assertIn("Reused real edition", out)
            self.assertIn("Already sent", out)
            self.assertEqual(len(sent), 1, "the same edition must never be emailed twice")

            code, out = self.run_cli("retry")
            self.assertIn("Nothing waiting to be sent", out)
            self.assertEqual(len(sent), 1)

    def test_a_failed_send_keeps_the_pdf_and_retry_delivers_it_later(self):
        (self.root / "config" / "sources.yaml").write_text(
            "sources:\n"
            f"  - {{id: lab, name: 'Lab Blog', kind: company, reliability: 5, feed_url: '{self.base}/lab.xml'}}\n")
        self.write_secrets()
        results = iter([SendResult(False, 3, "SMTPServerDisconnected: down"), SendResult(True, 1)])
        with mock.patch("aoc.delivery.deliver.send_email", lambda *a, **k: next(results)):
            code, out = self.run_cli("brew", "--send")
            self.assertEqual(code, 1)
            self.assertIn("scripts/aoc retry", out)
            self.assertTrue(list((self.root / "output").glob("AI-Over-Coffee-*.pdf")))
            code, out = self.run_cli("retry")
            self.assertEqual(code, 0, out)
            self.assertIn("Sent to", out)


if __name__ == "__main__":
    unittest.main()
