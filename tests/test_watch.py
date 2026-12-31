import importlib.util
import unittest
from datetime import datetime, timezone

from aoc.delivery.mailer import SendResult

from helpers import ROOT

spec = importlib.util.spec_from_file_location("watch", ROOT / "scripts" / "watch.py")
watch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(watch)
SITE = {"page": "https://page.test/", "api": "https://api.test", "key": "public"}
ENV = {"GITHUB_REPOSITORY": "me/paper", "GH_TOKEN": "t", "STARTED_BY": "supabase", "AOC_NOTES_KEY": "private-key",
       "AOC_SMTP_USER": "me@example.com", "AOC_SMTP_PASSWORD": "abcd", "AOC_MAIL_TO": "you@example.com", "RUN_URL": "https://run.test/1"}
MADE = [{"created_at": "2026-12-31T00:01:00Z", "workflow_run": {"head_branch": "master"}}]
FAILED = [{"status": "completed", "created_at": "2026-12-31T00:00:05Z", "html_url": "https://run.test/9"}]


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.made, self.runs, self.state, self.editions, self.history = MADE, [], "active", [{"day": "2026-12-31"}], []
        self.alerts, self.down, self.saved, self.sent, self.enabled, self.checks_by = 0, "", [], [], 0, []

    def get(self, url, headers=None, body=None, method=None):
        if self.down and self.down in url:
            raise watch.Unreachable("error 500")
        if "name=edition-" in url:
            return {"artifacts": self.made}
        if "name=alert-" in url:
            return {"total_count": self.alerts}
        if "health.yml/runs" in url:
            return {"workflow_runs": [{"display_title": t} for t in self.checks_by]}
        if "/runs?" in url:
            return {"workflow_runs": self.runs}
        if url.endswith("/enable"):
            self.enabled += 1
            return None
        if url.endswith("daily.yml"):
            return {"state": self.state}
        if url.endswith("nb_range"):
            return {"editions": self.editions}
        if url.endswith("nb_health"):
            return self.history
        if url.endswith("nb_check"):
            self.saved.append(body["report"])
        return None

    def check(self, hour=7, minute=0, ok=True, **env):
        """Run at this time in Dhaka on 31 December; returns the exit code and each check's state."""
        now = datetime(2026, 12, 31, hour, minute, tzinfo=watch.TZ).astimezone(timezone.utc)
        code = watch.main({**ENV, **env}, now, self.get, lambda s, m: self.sent.append(m) or SendResult(ok, 1, None if ok else "x"), SITE)
        return code, {c["id"]: c["state"] for c in self.saved[-1]["checks"]} if self.saved else {}

    def test_a_healthy_day_sends_no_email(self):
        code, states = self.check()
        self.assertEqual((code, set(states.values()), self.sent), (0, {"ok"}, []))
        self.assertIn("Sent at 06:01", self.saved[0]["checks"][0]["detail"])

    def test_a_missing_paper_is_emailed_once_a_day(self):
        self.made, self.runs, self.editions = [], FAILED, []
        _, states = self.check()
        self.assertEqual(states["paper"], "bad")
        self.assertIn("not sent", self.sent[0]["Subject"])
        self.assertIn("https://run.test/9", self.sent[0].get_content())
        self.assertNotIn("private-key", self.sent[0].get_content())
        self.history = [{"at": "2026-12-31T01:00:00+00:00", "report": self.saved[0]}]
        self.check(10)
        self.assertEqual(len(self.sent), 1)
        self.down = "page.test"                                   # something new is worth another email
        self.check(13)
        self.assertEqual(len(self.sent), 2)

    def test_the_daily_runs_own_error_email_is_not_repeated(self):
        self.made, self.runs, self.editions, self.alerts = [], FAILED, [], 1
        self.assertEqual(self.check()[1]["paper"], "bad")
        self.assertEqual(self.sent, [])

    def test_early_or_in_progress_is_not_a_problem(self):
        self.made, self.editions = [], []
        self.assertEqual(self.check(6, 10)[1]["paper"], "wait")
        self.assertEqual(self.check(7)[1]["paper"], "bad")
        self.runs = [{"status": "in_progress"}]
        self.assertEqual(self.check(7)[1]["paper"], "wait")

    def test_a_job_github_switched_off_is_switched_on_again(self):
        self.state = "disabled_inactivity"
        self.assertEqual((self.check()[1]["job"], self.enabled), ("ok", 1))
        self.state = "disabled_manually"                          # that was a person's choice
        self.assertEqual((self.check()[1]["job"], self.enabled), ("bad", 1))

    def test_a_dead_key_and_a_silent_storage_are_found(self):
        self.assertEqual(self.check(STARTED_BY="by hand")[1]["starter"], "bad")
        self.checks_by = ["Health check (supabase)"]
        self.assertEqual(self.check(STARTED_BY="by hand")[1]["starter"], "ok")
        self.down = "api.test"
        self.assertEqual(self.check()[0], 1)                      # cannot be saved: the run itself turns red
        self.assertIn("Notebook storage: It could not be checked", self.sent[-1].get_content())

    def test_an_email_that_fails_is_tried_again_next_time(self):
        self.made, self.editions = [], []
        self.assertEqual(self.check(ok=False)[0], 1)
        self.assertEqual(self.saved[0]["mailed"], [])

    def test_a_paper_missing_from_the_notebook_is_found(self):
        self.editions = []
        self.assertEqual(self.check()[1]["notebook"], "bad")


if __name__ == "__main__":
    unittest.main()
