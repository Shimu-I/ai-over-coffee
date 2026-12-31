import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import yaml

from aoc import db, notebook
from aoc.config import load_config
from aoc.editorial import older

from helpers import ROOT

CFG = load_config(ROOT)
NOW = datetime(2026, 12, 31, 1, tzinfo=timezone.utc)
STORIES = {                                       # different events, so they are not taken for one story
    "Orion": ("Orion releases open-weights reasoning model", "The open-weights model writes code and explains each step it takes."),
    "Fresh": ("New inference chip for data centers launched", "The launched accelerator halves the electricity that large clusters need."),
    "Printed": ("Regulators publish new AI safety rules", "Companies must report serious incidents within three days under the regulation."),
    "Ancient": ("Hospital robots learn to fold laundry", "A robotics team released its benchmark for soft objects."),
}


class OlderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.conn = db.init_db(Path(tmp.name) / "t.db")
        self.addCleanup(self.conn.close)
        db.sync_sources(self.conn, [{"id": s, "name": s.title(), "kind": "company", "reliability": 5} for s in ("alpha", "beta", "gamma")])
        self.edition = SimpleNamespace(day=date(2026, 12, 31), headlines=[], also=[])

    def add(self, name, days, source="alpha", used=None):
        when = (NOW - timedelta(days=days)).isoformat()
        with self.conn:
            self.conn.execute("INSERT INTO articles(source_id, title, url, url_norm, summary, published_at, fetched_at, used_in_edition) "
                              "VALUES (?,?,?,?,?,?,?,?)", (source, STORIES[name][0], f"https://x.test/{name}",
                                                             f"x.test/{name}", STORIES[name][1], when, when, used))

    def picks(self):
        return [i["url"].rsplit("/", 1)[1] for i in older.recent_weeks(self.conn, CFG, ROOT, self.edition, NOW)]

    def test_only_unprinted_stories_from_recent_weeks(self):
        self.add("Orion", 10)
        self.add("Fresh", 1, "beta")
        self.add("Printed", 9, "beta", used="2026-12-23")
        self.add("Ancient", 80, "gamma")
        self.assertEqual(self.picks(), ["Orion"])
        (item,) = older.recent_weeks(self.conn, CFG, ROOT, self.edition, NOW)
        self.assertEqual((item["kind"], item["when"], item["id"][:2]), ("older", "21 December", "o_"))

    def test_what_the_page_has_shown_does_not_come_back(self):
        self.add("Orion", 10)
        with self.conn:
            self.conn.execute("INSERT INTO editions(edition_date, status, kind, digest) VALUES ('2026-12-30', 'sent', 'real', ?)",
                              ('{"items": [{"url": "https://x.test/Orion"}]}',))
        self.assertEqual(self.picks(), [])

    def test_the_notebook_remembers_when_the_history_is_lost(self):
        self.add("Orion", 10)
        nb = SimpleNamespace(ready=True, call=lambda *a, **k: {"editions": [{"items": [{"url": "https://x.test/Orion"}]}]})
        with mock.patch.object(older.Notebook, "load", return_value=nb):
            self.assertEqual(self.picks(), [])
        nb.call = mock.Mock(side_effect=notebook.NotebookError("HTTP 503"))
        with mock.patch.object(older.Notebook, "load", return_value=nb):
            self.assertEqual(self.picks(), ["Orion"])

    def test_trouble_never_stops_the_paper(self):
        with mock.patch.object(older, "recent_weeks", side_effect=ValueError("x")):
            self.assertEqual([i["topic"] for i in older.older_items(self.conn, CFG, ROOT, self.edition, NOW)], ["Landmark"])
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(older.landmark(Path(empty), date(2027, 1, 1)), [])

    def test_the_landmark_list_is_complete_and_takes_turns(self):
        found = yaml.safe_load((ROOT / "config" / "landmarks.yaml").read_text(encoding="utf-8"))["landmarks"]
        self.assertEqual(len({m["url"] for m in found}), len(found))
        for m in found:
            self.assertTrue(m["url"].startswith("https://") and m["title"] and m["by"] and m["why"].endswith(".") and 1940 < m["year"] < 2100, m)
        seen = [older.landmark(ROOT, date(2027, 1, 1) + timedelta(days=n))[0]["url"] for n in range(len(found))]
        self.assertEqual(len(set(seen)), len(found))


if __name__ == "__main__":
    unittest.main()
