import unittest
from datetime import date

from aoc.learning import library as lib
from aoc.learning import puzzle as pz

LEARNING = lib.load_learning()
D = date(2026, 11, 25)


class LibraryTests(unittest.TestCase):
    def test_shipped_library_is_valid_and_rich_enough(self):
        self.assertGreaterEqual(len(LEARNING.concepts), 16)
        self.assertGreaterEqual(len(LEARNING.quiz), 10)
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
        good.puzzle_words.append("TOOLONGWORDHERE")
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

    def test_quiz_pick_is_deterministic(self):
        self.assertEqual(lib.pick_quiz(LEARNING.quiz, D), lib.pick_quiz(LEARNING.quiz, D))
        self.assertEqual(len(lib.pick_quiz(LEARNING.quiz, D, 3)), 3)


class PuzzleTests(unittest.TestCase):
    TITLES = ["Acme releases open-weights reasoning model Orion", "Gemini gets faster inference on new chips"]

    def test_every_listed_word_is_really_in_the_grid(self):
        p = pz.make_puzzle(self.TITLES, LEARNING.puzzle_words, seed=D.toordinal())
        self.assertGreaterEqual(len(p.words), 6)
        self.assertEqual(len(p.grid), 12)
        for w in p.words:
            self.assertTrue(pz.find_word(p, w), w)
            r, c, dr, dc = p.placements[w]
            self.assertEqual("".join(p.grid[r + dr * i][c + dc * i] for i in range(len(w))), w)

    def test_deterministic_per_seed_and_different_across_seeds(self):
        a = pz.make_puzzle(self.TITLES, LEARNING.puzzle_words, seed=5)
        b = pz.make_puzzle(self.TITLES, LEARNING.puzzle_words, seed=5)
        c = pz.make_puzzle(self.TITLES, LEARNING.puzzle_words, seed=6)
        self.assertEqual(a.grid, b.grid)
        self.assertNotEqual(a.grid, c.grid)

    def test_words_avoid_blocklist_and_overlaps(self):
        words = pz.pick_words(["Models killed it: Gemini ORION releases", "Death of benchmark?"],
                              LEARNING.puzzle_words, seed=1)
        for bad in pz.BLOCKLIST:
            self.assertNotIn(bad, words)
        for a in words:
            for b in words:
                if a != b:
                    self.assertNotIn(a, b)

    def test_news_words_can_appear_in_the_puzzle(self):
        seen = set()
        for seed in range(30):
            seen |= set(pz.pick_words(["Gemini ORION releases"], LEARNING.puzzle_words, seed))
        self.assertTrue({"GEMINI", "ORION"} & seen)

    def test_works_with_no_headlines(self):
        p = pz.make_puzzle([], LEARNING.puzzle_words, seed=3)
        self.assertGreaterEqual(len(p.words), 6)
        self.assertEqual(len(p.key()), len(p.words))

    def test_non_ascii_titles_do_not_crash(self):
        p = pz.make_puzzle(["Café Ünïcode 日本語 モデル released"], LEARNING.puzzle_words, seed=2)
        self.assertTrue(p.words)


if __name__ == "__main__":
    unittest.main()
