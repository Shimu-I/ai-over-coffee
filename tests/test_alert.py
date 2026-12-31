import importlib.util
import tempfile
import unittest
from pathlib import Path

from aoc.delivery.mailer import SendResult

from helpers import ROOT

spec = importlib.util.spec_from_file_location("alert", ROOT / "scripts" / "alert.py")
alert = importlib.util.module_from_spec(spec)
spec.loader.exec_module(alert)
ENV = {"AOC_SMTP_USER": "me@example.com", "AOC_SMTP_PASSWORD": "abcd efgh ijkl", "AOC_MAIL_TO": "you@example.com",
       "AOC_NOTES_KEY": "private-key-1", "RUN_URL": "https://example.com/run/1"}


class AlertTests(unittest.TestCase):
    def run_with(self, log, *flags, env=ENV, ok=True):
        sent = []
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "brew.log"
            if log is not None:
                path.write_text(log)
            code = alert.main([str(path), *flags], env, lambda s, m: sent.append(m) or SendResult(ok, 1, None if ok else "no network"))
        return code, sent

    def test_the_email_holds_the_error_the_link_and_no_secrets(self):
        code, sent = self.run_with("collected\ncould not build the edition: too long\nkey private-key-1 abcdefghijkl abcd efgh ijkl\n")
        body = sent[0].get_content()
        self.assertEqual((code, sent[0]["To"]), (0, "you@example.com"))
        self.assertIn("not sent", sent[0]["Subject"])
        self.assertIn("THE ERROR\ncould not build the edition: too long", body)
        self.assertIn("https://example.com/run/1", body)
        for secret in ("private-key-1", "abcdefghijkl", "abcd efgh ijkl"):
            self.assertNotIn(secret, body)

    def test_a_run_that_stopped_early_still_sends_an_email(self):
        _, sent = self.run_with(None, "--last")
        self.assertIn("stopped before the paper was started", sent[0].get_content())
        self.assertIn("last automatic try", sent[0].get_content())

    def test_test_email_says_so_and_a_failed_email_is_reported(self):
        code, sent = self.run_with("ERROR: x", "--test", ok=False)
        self.assertEqual(code, 1)
        self.assertIn("TEST", sent[0]["Subject"])
        self.assertEqual(self.run_with("x", env={}), (0, []))


if __name__ == "__main__":
    unittest.main()
