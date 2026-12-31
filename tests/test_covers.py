import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from PIL import Image

from aoc.learning import library as lib
from aoc.pdf import covers

from helpers import ROOT

COVERS = covers.load_covers(ROOT)
START = date(2026, 12, 30)


class RotationTests(unittest.TestCase):
    def test_photos_are_numbered_and_all_described(self):
        self.assertEqual([c.name for c in COVERS], [f"{i:02d}" for i in range(1, len(COVERS) + 1)])
        self.assertTrue(all(c.scene != c.name for c in COVERS))

    def test_never_the_same_photo_or_scene_two_days_running_and_all_get_used(self):
        days = [covers.cover_for(START + timedelta(n), COVERS) for n in range(400)]
        for a, b in zip(days, days[1:]):
            self.assertNotEqual(a.scene, b.scene)
        self.assertEqual(set(days[:len(COVERS)]), set(COVERS))
        self.assertEqual(covers.cover_for(START, COVERS), days[0])             # a rebuild keeps the photo

    def test_the_last_photo_is_skipped_even_when_photos_were_added(self):
        for n in range(60):
            would = covers.cover_for(START + timedelta(n), COVERS)
            self.assertNotEqual(covers.cover_for(START + timedelta(n), COVERS, would.name), would)

    def test_no_photos_is_fine(self):
        self.assertEqual(covers.load_covers(Path("/nowhere")), [])
        self.assertIsNone(covers.cover_for(START, []))


class ReadabilityTests(unittest.TestCase):
    def test_text_is_readable_even_on_a_white_photo(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "01.jpg"
            Image.new("RGB", (1600, 900), "white").save(path)
            im = Image.open(covers.band_image(covers.Cover(path), 595, 474, 0.59, 0.32))
        self.assertLessEqual(covers.brightest(im, (0, 0.32, 0.59, 1)), 0.06)
        self.assertLessEqual(covers.brightest(im, (0, 0, 1, 0.09)), 0.06)
        self.assertLessEqual(covers.brightest(im, (0, 0.09, 1, 0.32)), 0.21)

    def test_a_shipped_photo_of_each_scene(self):
        for c in {c.scene: c for c in COVERS}.values():
            im = Image.open(covers.band_image(c, 595, 474, 0.59, 0.32))
            self.assertLessEqual(covers.brightest(im, (0, 0.32, 0.59, 1)), 0.06, c.name)


class SitePhotoTests(unittest.TestCase):
    def test_web_copies_match_the_page(self):
        import importlib.util
        import json
        spec = importlib.util.spec_from_file_location("site_photos", ROOT / "scripts" / "site_photos.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.load_covers = lambda root: COVERS[:2]
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(mod.main(Path(tmp)), 0)
            listed = json.loads((Path(tmp) / "photos.json").read_text())
            self.assertEqual([p["name"] for p in listed], ["01", "02"])
            self.assertTrue((Path(tmp) / "01-s.webp").stat().st_size < 80_000)
            self.assertTrue((Path(tmp) / "01-b.webp").stat().st_size < 15_000)

    def test_the_cup_has_every_picture_the_page_asks_for(self):
        for name in [f"{n}{s}" for n in range(7) for s in ("", "-s")] + ["bean0", "bean1", "bean2"]:
            self.assertLess(100, (ROOT / "site" / "cup" / f"{name}.webp").stat().st_size, name)


class SubjectTests(unittest.TestCase):
    ASKS = {"business": ["Smart bet, or bubble?"], "security": ["Could it happen to you?"], "industry": ["Will it matter?"]}

    def line(self, title, theme="business"):
        return lib.subject_line(title, theme, self.ASKS, START)

    def test_the_headline_then_a_question(self):
        self.assertEqual(self.line("Lab raises a billion"), "Lab raises a billion. Smart bet, or bubble?")
        self.assertEqual(self.line("Hackers steal model code"), "Hackers steal model code. Could it happen to you?")
        self.assertEqual(self.line("Is this a bubble?"), "Is this a bubble?")
        self.assertEqual(self.line("Something else", "unknown"), "Something else. Will it matter?")

    def test_long_headlines_end_at_a_natural_place(self):
        tail = " and a great many more words that nobody could ever fit in one subject line today"
        self.assertEqual(lib.short_headline("Chip maker funded an explosion of startups — now it may leave them" + tail),
                         "Chip maker funded an explosion of startups")
        self.assertTrue(lib.short_headline("After a year of security gaps, the regulator raises concerns" + tail).startswith(
            "After a year of security gaps, the regulator"))
        self.assertEqual(lib.short_headline('Firm calls the theft "large, but contained" while others' + tail),
                         'Firm calls the theft "large, but contained"')


if __name__ == "__main__":
    unittest.main()
