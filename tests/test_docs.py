import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def numbered(folder: Path, width: int):
    pat = re.compile(rf"^(\d{{{width}}})-[a-z0-9-]+\.md$")
    found = {}
    for p in sorted(folder.glob("*.md")):
        m = pat.match(p.name)
        if not m:
            raise AssertionError(f"{p.name} does not match NNN-slug.md ({width} digits)")
        found[int(m.group(1))] = p
    return found


class DocsTests(unittest.TestCase):
    def test_core_files_exist(self):
        for name in ("README.md", "STRUCTURE.md", "roadmap.md", "features.md", "ideas.md"):
            self.assertTrue((DOCS / name).is_file(), name)

    def test_decisions_are_consecutive(self):
        nums = sorted(numbered(DOCS / "decisions", 4))
        self.assertEqual(nums, list(range(1, len(nums) + 1)), "decision numbers must be 0001.. with no gaps")

    def test_patch_notes_are_consecutive_and_cover_current_level(self):
        nums = sorted(numbered(DOCS / "patches", 3))
        self.assertEqual(nums, list(range(1, len(nums) + 1)), "patch notes must be 001.. with no gaps")
        level_file = ROOT / "PATCH_LEVEL"
        if level_file.exists():
            self.assertGreaterEqual(nums[-1], int(level_file.read_text().strip() or 0))

    def test_index_lists_every_decision_and_patch(self):
        index = (DOCS / "README.md").read_text(encoding="utf-8")
        for folder in ("decisions", "patches"):
            for p in (DOCS / folder).glob("*.md"):
                self.assertIn(f"{folder}/{p.name}", index, f"{folder}/{p.name} missing from docs/README.md")

    def test_every_decision_has_status_and_date(self):
        for p in (DOCS / "decisions").glob("*.md"):
            text = p.read_text(encoding="utf-8")
            self.assertRegex(text, r"- Status: ", p.name)
            self.assertRegex(text, r"- Date: \d{4}-\d{2}-\d{2}", p.name)


if __name__ == "__main__":
    unittest.main()
