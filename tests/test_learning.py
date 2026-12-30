import unittest
from datetime import date

from aoc.learning import library as lib

LEARNING = lib.load_learning()
D = date(2026, 11, 25)


class LibraryTests(unittest.TestCase):
    def test_shipped_library_is_valid_and_rich_enough(self):
        self.assertGreaterEqual(len(LEARNING.concepts), 16)
        self.assertGreaterEqual(sum(map(len, LEARNING.brainstorm.values())), 25)
        self.assertGreaterEqual(len(LEARNING.habits), 14)
        self.assertGreaterEqual(len([c for c in LEARNING.concepts if c.foundation]), 6)
        urls = [r.url for c in LEARNING.concepts for r in c.resources]
        self.assertEqual(len(urls), len(set(urls)), "duplicate resource URL")

    def test_validation_rejects_bad_content(self):
        good = lib.load_learning()
        good.concepts[0].resources[0].url = "http://insecure.test"
        with self.assertRaises(ValueError):
            lib.validate(good)
        good = lib.load_learning()
        good.brainstorm["model"].append("This is not a question.")
        with self.assertRaises(ValueError):
            lib.validate(good)

    def test_matching_prefers_more_hits_and_uses_word_boundaries(self):
        m = lib.match_concepts(["A new reasoning model uses chain-of-thought and test-time compute"], LEARNING.concepts)
        self.assertEqual(m[0][0].id, "reasoning-models")
        none = lib.match_concepts(["nothing relevant here at all"], LEARNING.concepts)
        self.assertEqual(none, [])
        # 'rag' must not match inside 'storage' or 'fragile'
        self.assertEqual(lib.match_concepts(["storage is fragile"], LEARNING.concepts), [])

    def test_study_five_is_always_five_distinct(self):
        for texts in ([], ["quantization of a lora adapter for rag with embeddings and agents"]):
            m = lib.match_concepts(texts, LEARNING.concepts)
            five = lib.study_five(m, LEARNING.concepts, D)
            self.assertEqual(len(five), 5)
            self.assertEqual(len({c.id for c in five}), 5)

    def test_study_rotation_changes_by_day_when_no_news_matches(self):
        a = [c.id for c in lib.study_five([], LEARNING.concepts, date(2026, 11, 25))]
        b = [c.id for c in lib.study_five([], LEARNING.concepts, date(2026, 11, 26))]
        self.assertNotEqual(a, b)

    def test_todo_is_exactly_ten_distinct_even_with_no_news(self):
        five = lib.study_five([], LEARNING.concepts, D)
        distinct = [("Big model released today by a lab", "Lab Blog"), ("Chip maker unveils new GPU", "Chip News"),
                    ("Regulators publish AI safety rules", "Policy Daily")]
        for heads, paper in (([], None), (distinct, "A paper about scaling"), ([distinct[0]] * 3, None)):
            todo = lib.todo_ten(heads, paper, five, LEARNING.habits, D)
            self.assertEqual(len(todo), 10)
            self.assertEqual(len(set(todo)), 10)

    def test_todo_uses_the_news_when_there_is_some(self):
        five = lib.study_five([], LEARNING.concepts, D)
        todo = lib.todo_ten([("Acme releases Orion", "Acme Blog")], "Paper X", five, LEARNING.habits, D)
        self.assertTrue(todo[0].startswith("Read the original: Acme releases Orion"))
        self.assertTrue(any("Skim the abstract" in t for t in todo))

    def ask(self, heads, papers=(), day=D):
        return lib.brainstorm(list(heads), list(papers), LEARNING.concepts[0], LEARNING.brainstorm, day)

    def test_brainstorm_asks_about_what_was_printed(self):
        qs = self.ask([("Acme opens Orion", "open"), ("New chip", "compute"), ("New law", "policy")], [("Paper X", "research")])
        self.assertEqual(len(qs), 6)
        self.assertEqual([q.about for q in qs[:4]], ["Acme opens Orion", "New chip", "New law", "Paper X"])
        self.assertIn(qs[0].text, LEARNING.brainstorm["open"])
        self.assertEqual(qs[4].about, LEARNING.concepts[0].name)
        self.assertEqual(qs[5].about, "Acme opens Orion + New chip")
        self.assertTrue(all(q.text.endswith("?") for q in qs))

    def test_brainstorm_is_six_distinct_questions_on_any_day(self):
        for n in range(40):
            for heads in ([], [("A", "model")], [("A", "model"), ("B", "model"), ("C", "model")]):
                day = date.fromordinal(D.toordinal() + n)
                qs = self.ask(heads, day=day)
                self.assertEqual(len({q.text for q in qs}), 6)
                self.assertEqual(qs, self.ask(heads, day=day))


if __name__ == "__main__":
    unittest.main()
