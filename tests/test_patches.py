import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from aoc import patches

HAVE_GIT = shutil.which("git") is not None
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t.t",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t.t"}


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, env=ENV, check=True, capture_output=True)


def make_project(root: Path):
    (root / "docs" / "patches").mkdir(parents=True)
    (root / "PATCH_LEVEL").write_text("002\n")
    (root / "PATCH_LOG").write_text("001  2026-11-25  Skeleton\n002  2026-11-26  Docs and applier\n")
    (root / "docs" / "patches" / "001-skeleton.md").write_text("# Patch 001 - Skeleton\n")
    (root / "docs" / "patches" / "002-docs.md").write_text("# Patch 002 - Docs and applier\n")
    (root / "docs" / "patches" / "003-engine.md").write_text("# Patch 003 - First edition\n")


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "proj"
        self.root.mkdir()
        make_project(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_without_git_reports_applied_and_unknown_commit_state(self):
        rows, info = patches.collect(self.root)
        by = {r.id: r for r in rows}
        self.assertEqual(sorted(by), ["001", "002", "003"])
        self.assertEqual(by["001"].applied_on, "2026-11-25")
        self.assertIsNone(by["003"].applied_on)
        self.assertIsNone(by["001"].commit)
        md = patches.render_markdown(rows, 2, info)
        self.assertIn("| 003 | First edition | not applied |", md)
        self.assertIn("no repo", md)

    def test_titles_come_from_log_then_docs(self):
        rows, _ = patches.collect(self.root)
        self.assertEqual({r.id: r.title for r in rows}["003"], "First edition")
        self.assertEqual({r.id: r.title for r in rows}["002"], "Docs and applier")

    @unittest.skipUnless(HAVE_GIT, "git not installed")
    def test_committed_and_pushed_states(self):
        bare = Path(self.tmp.name) / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        git(self.root, "symbolic-ref", "HEAD", "refs/heads/main")
        git(self.root, "remote", "add", "origin", str(bare))
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "feat: skeleton (patch 001)")
        git(self.root, "push", "-q", "origin", "main")
        (self.root / "extra.txt").write_text("x")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "docs: more (patch 002)")  # committed, not pushed

        rows, info = patches.collect(self.root)
        by = {r.id: r for r in rows}
        self.assertTrue(by["001"].commit)
        self.assertEqual(by["001"].pushed_to, "yes (origin/main)")
        self.assertTrue(by["002"].commit)
        self.assertEqual(by["002"].pushed_to, "no")
        self.assertIsNone(by["003"].commit)
        self.assertEqual(info["branch"], "main")

    @unittest.skipUnless(HAVE_GIT, "git not installed")
    def test_repo_without_remote(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "feat: skeleton (patch 001)")
        rows, _ = patches.collect(self.root)
        self.assertEqual({r.id: r for r in rows}["001"].pushed_to, "no remote")

    def test_write_ledger_creates_file_in_history_folder(self):
        path = patches.write_ledger(self.root)
        self.assertEqual(path, self.root / ".patch-history" / "LEDGER.md")
        text = path.read_text()
        self.assertIn("# Patch ledger", text)
        self.assertIn("Project level: **002**", text)


if __name__ == "__main__":
    unittest.main()
