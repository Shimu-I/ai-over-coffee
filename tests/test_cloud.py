import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from aoc import cloud, scheduler
from aoc.config import load_config
from reportlab.pdfgen.canvas import Canvas

from helpers import ROOT


def five_pages(path: Path, pages=5):
    c = Canvas(str(path), pageCompression=0)
    for _ in range(pages):
        for i in range(12):
            c.drawString(72, 700 - i * 15, "A line of readable text that stands in for a real page.")
        c.showPage()
    c.save()


class CloudTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dest = Path(self.tmp.name) / "papers"
        self.cfg = load_config(ROOT)
        self.cfg["cloud"] |= {"repo": "me/paper", "folder": str(self.dest)}
        self.listing = "edition-2026-12-29\t11\nedition-2026-12-30\t12\nedition-2026-12-30\t15\nedition-../../x\t9\n"
        self.pages, self.downloads, self.state = 5, [], "active"

    def runner(self, cmd):
        if cmd[:3] == ["gh", "api", "--paginate"]:
            return 0, self.listing, ""
        if cmd[:2] == ["gh", "api"]:
            return 0, f'{{"state": "{self.state}"}}', ""
        if cmd[:3] == ["gh", "run", "download"]:
            self.downloads.append(cmd[3])
            day = cmd[cmd.index("-n") + 1].removeprefix("edition-")
            five_pages(Path(cmd[-1]) / self.filename(day), self.pages)
            return 0, "", ""
        return 1, "", "unexpected"

    @staticmethod
    def filename(day):                 # one from before the names had a number and a headline, and a new one
        return f"AI-Over-Coffee-{day}.pdf" if day == "2026-12-29" else f"No. 2, {int(day[8:])} December 2026, A headline.pdf"

    def late(self, hour, listing="", started="0"):
        """Run the hourly download at this hour (Dhaka) on 31 December; returns how many papers it started."""
        calls = []

        def runner(cmd):
            calls.append(cmd)
            if cmd[:3] == ["gh", "api", "--paginate"]:
                return 0, listing, ""
            if cmd[:2] == ["gh", "api"]:
                return 0, started + "\n", ""
            return self.runner(cmd) if cmd[1] != "workflow" else (0, "", "")
        cloud.sync(self.cfg, ROOT, runner, datetime(2026, 12, 31, hour - 6, 40, tzinfo=timezone.utc))
        return sum(c[:3] == ["gh", "workflow", "run"] for c in calls)

    def test_a_paper_github_never_started_is_started_from_here(self):
        self.assertEqual(self.late(7), 1)
        self.assertEqual(self.late(6), 0, "not overdue yet")
        self.assertEqual(self.late(9, started="1"), 0, "it did start: a failure emails its own error")
        self.assertEqual(self.late(9, listing="edition-2026-12-31\t20\n"), 0, "already made")

    def names(self):
        return sorted(p.name for p in self.dest.iterdir())

    def test_missed_editions_are_downloaded_once_newest_build_first(self):
        res = cloud.sync(self.cfg, ROOT, self.runner)
        self.assertTrue(res.ok, res.message)
        self.assertEqual(self.names(), ["AI-Over-Coffee-2026-12-29.pdf", "No. 2, 30 December 2026, A headline.pdf"])
        self.assertEqual(self.downloads, ["11", "15"])
        self.assertEqual(cloud.sync(self.cfg, ROOT, self.runner).saved, [])
        self.assertEqual(len(self.downloads), 2)

    def test_a_broken_pdf_is_never_saved(self):
        self.pages = 2
        res = cloud.sync(self.cfg, ROOT, self.runner)
        self.assertFalse(res.ok)
        self.assertEqual(self.names(), [])

    def test_offline_is_reported_and_harmless(self):
        res = cloud.sync(self.cfg, ROOT, lambda c: (1, "", "no network"))
        self.assertFalse(res.ok)
        self.assertFalse(self.dest.exists())

    def test_repo_is_read_from_the_git_remote(self):
        self.cfg["cloud"]["repo"] = None
        for url in ("git@github.com:me/paper.git\n", "https://github.com/me/paper\n", "https://github.com/me/paper.git\n"):
            self.assertEqual(cloud.find_repo(self.cfg, ROOT, lambda c, u=url: (0, u, "")), "me/paper")

    def test_check_flags_a_disabled_workflow_and_old_papers(self):
        now = datetime(2026, 12, 30, 6, 0, tzinfo=timezone.utc)
        cloud.sync(self.cfg, ROOT, self.runner)
        self.assertEqual(cloud.check(self.cfg, ROOT, self.runner, now), [])
        self.state = "disabled_inactivity"
        self.assertIn("gh workflow enable", cloud.check(self.cfg, ROOT, self.runner, now)[0])
        self.state = "active"
        self.assertIn("aoc sync", cloud.check(self.cfg, ROOT, self.runner, datetime(2027, 1, 5, tzinfo=timezone.utc))[0])

    def test_cloud_schedule_installs_only_the_sync_timer(self):
        units = scheduler.render_units(self.cfg, ROOT, scheduler.CLOUD_JOBS)
        self.assertEqual(sorted(units), ["aoc-sync.service", "aoc-sync.timer"])
        self.assertIn("OnStartupSec=2min", units["aoc-sync.timer"])
        self.assertIn(" sync\n", units["aoc-sync.service"])

    def test_switching_to_cloud_removes_the_local_timers(self):
        d = Path(self.tmp.name) / "units"
        scheduler.install(self.cfg, ROOT, runner=lambda c: (0, "Linger=yes", ""), target_dir=d)
        scheduler.install(self.cfg, ROOT, runner=lambda c: (0, "Linger=yes", ""), target_dir=d, jobs=scheduler.CLOUD_JOBS)
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["aoc-sync.service", "aoc-sync.timer"])


if __name__ == "__main__":
    unittest.main()
