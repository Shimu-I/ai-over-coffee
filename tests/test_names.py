import unittest
from datetime import date

from aoc.names import LONGEST, day_of, paper_name, rename


class NameTests(unittest.TestCase):
    def test_number_date_and_headline(self):
        name = paper_name(3, date(2027, 1, 1), "OpenAI: a new model")
        self.assertEqual(name, "No. 3, 1 January 2027, OpenAI - a new model.pdf")
        self.assertEqual(day_of(name), "2027-01-01")
        self.assertEqual(paper_name(3, date(2027, 1, 1), " ?? "), "No. 3, 1 January 2027.pdf")
        self.assertEqual(day_of("No. 3, 1 January 2027.pdf"), "2027-01-01")

    def test_headlines_that_would_break_a_file_name(self):
        for title in ('a/b\\c:d*e?f"g<h>i|j', "line\none\x00two", "../../etc/passwd", "word " * 80, "x" * 300, "\u8bed" * 200, "Ends with dots..."):
            name = paper_name(12, date(2027, 2, 28), title)
            self.assertFalse(set(name) & set('/\\:*?"<>|\n\x00'), name)
            self.assertLess(len(name.encode()), 255)
            self.assertLessEqual(len(name), LONGEST + 40)
            self.assertNotIn("..pdf", name)
            self.assertEqual(day_of(name), "2027-02-28")

    def test_other_files_are_not_papers(self):
        for name in ("SAMPLE-AI-Over-Coffee-20261231-010101.pdf", "notes.pdf", "No. 3, 31 Foo 2027.pdf", "No. 3, 31 February 2027.pdf"):
            self.assertIsNone(day_of(name), name)

    def test_old_names_are_completed_when_the_number_is_known(self):
        old = "AI-Over-Coffee-2026-12-30.pdf"
        self.assertEqual(rename(old, "No. 1", "First"), "No. 1, 30 December 2026, First.pdf")
        self.assertEqual(rename(old, None, "First"), old)
        self.assertEqual(rename("No. 1, 30 December 2026, First.pdf", "No. 9", "Other"), "No. 1, 30 December 2026, First.pdf")


if __name__ == "__main__":
    unittest.main()
