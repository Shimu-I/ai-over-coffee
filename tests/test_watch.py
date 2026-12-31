import base64
import importlib.util
import io
import unittest
import zipfile
from datetime import datetime, timezone

from aoc.delivery.mailer import SendResult

from helpers import ROOT

spec = importlib.util.spec_from_file_location("watch", ROOT / "scripts" / "watch.py")
watch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(watch)
SITE = {"page": "https://page.test/", "api": "https://api.test", "key": "public"}
ENV = {"GITHUB_REPOSITORY": "me/paper", "GH_TOKEN": "t", "STARTED_BY": "supabase", "AOC_NOTES_KEY": "private-key",
       "AOC_SMTP_USER": "me@example.com", "AOC_SMTP_PASSWORD": "abcd", "AOC_MAIL_TO": "you@example.com", "RUN_URL": "https://run.test/1"}
MADE = [{"id": 5, "created_at": "2026-12-31T00:01:00Z", "workflow_run": {"head_branch": "master"}}]
FAILED = [{"status": "completed", "created_at": "2026-12-31T00:00:05Z", "html_url": "https://run.test/9"}]


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.made, self.runs, self.state, self.editions, self.history = MADE, [], "active", [{"day": "2026-12-31"}], []
        self.alerts, self.down, self.saved, self.sent, self.enabled, self.checks_by = 0, "", [], [], 0, []
        self.papers, self.stored = [{"day": "2026-12-31", "serial": "No. 2", "title": "A headline", "kept": True}], []
        self.system = {"bytes": 12_000_000, "key_ends": "2027-12-30 18:00:00 UTC"}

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
        if url.endswith("nb_papers"):
            return self.papers
        if url.endswith("nb_system"):
            return self.system
        if url.endswith("nb_keep"):
            self.stored.append(body)
        if url.endswith("nb_check"):
            self.saved.append(body["report"])
        return None

    def grab(self, url, headers):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("AI-Over-Coffee-2026-12-31.pdf", b"%PDF-1.4 paper")
        return out.getvalue() if self.down != "zip" else b"broken"

    def test_a_pdf_not_in_the_notebook_yet_is_added_with_its_full_name(self):
        self.papers[0]["kept"] = False
        self.papers.append({"day": "2026-06-01", "serial": None, "title": None, "kept": False})     # GitHub no longer has it
        self.assertEqual(self.check()[1]["archive"], "ok")
        (got,) = self.stored
        self.assertEqual((got["d"], got["name"]), ("2026-12-31", "No. 2, 31 December 2026, A headline.pdf"))
        self.assertEqual(base64.b64decode(got["pdf"]), b"%PDF-1.4 paper")
        self.down = "zip"
        self.assertEqual(self.check()[1]["archive"], "bad")

    def test_a_key_near_its_end_is_told_weekly(self):
        self.system["key_ends"] = "2027-01-15 18:00:00 UTC"
        self.assertEqual(self.check()[1]["key"], "bad")
        self.assertIn("ends in 15 days", self.sent[0].get_content())
        self.history = [{"at": "2026-12-27T01:00:00+00:00", "report": self.saved[0]}]
        self.check()
        self.assertEqual(len(self.sent), 1, "told four days ago")
        self.history[0]["at"] = "2026-12-24T01:00:00+00:00"
        self.check()
        self.assertEqual(len(self.sent), 2, "a week ago")

    def test_a_weekly_reminder_is_not_pushed_back_by_another_problem(self):
        self.system["key_ends"], self.down = "2027-01-15 18:00:00 UTC", "page.test"
        self.history = [{"at": "2026-12-27T01:00:00+00:00", "report": {"mailed": ["key"]}}]
        self.check()
        self.assertEqual(self.saved[0]["mailed"], ["page"])

    def test_full_storage_and_dead_sources_are_found(self):
        self.system["bytes"] = 390_000_000
        self.editions = [{"day": "2026-12-31", "items": [{"kind": "sources", "tried": 46, "ok": 30, "failing": [f"S{i}" for i in range(12)]}]}]
        states = self.check()[1]
        self.assertEqual((states["space"], states["sources"]), ("bad", "bad"))
        self.assertIn("78% full", self.sent[0].get_content())
        self.editions[0]["items"][0] |= {"ok": 44, "failing": ["S1"]}
        self.assertNotIn("sources", self.check()[1])

    def test_storage_down_is_told_by_the_daily_run(self):
        self.down = "api.test"
        now = datetime(2026, 12, 31, 1, tzinfo=timezone.utc)
        self.assertEqual(watch.main(ENV, now, self.get, lambda s, m: self.sent.append(m), SITE, self.grab, only_keep=True), 1)
        self.assertIn("The paper was sent, but", self.sent[0].get_content())

    def test_keep_alone_stores_todays_paper_again(self):
        now = datetime(2026, 12, 31, 1, tzinfo=timezone.utc)
        self.assertEqual(watch.main(ENV, now, self.get, None, SITE, self.grab, only_keep=True), 0)
        self.assertEqual((len(self.stored), self.saved), (1, []))

    def check(self, hour=7, minute=0, ok=True, **env):
        """Run at this time in Dhaka on 31 December; returns the exit code and each check's state."""
        now = datetime(2026, 12, 31, hour, minute, tzinfo=watch.TZ).astimezone(timezone.utc)
        code = watch.main({**ENV, **env}, now, self.get, lambda s, m: self.sent.append(m) or SendResult(ok, 1, None if ok else "x"), SITE, self.grab)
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
