import unittest

from aoc.processing.dedupe import Item, cluster


class DedupeTests(unittest.TestCase):
    def groups(self, titles):
        items = [Item(i, t, "s") for i, t in enumerate(titles)]
        return sorted(sorted(g) for g in cluster(items))

    def test_same_announcement_different_wording_is_merged(self):
        g = self.groups([
            "Acme Labs releases open-weights reasoning model Orion",
            "Acme Labs releases Orion, an open-weights reasoning model",
            "Quantum chip startup raises funding round",
        ])
        self.assertEqual(g, [[0, 1], [2]])

    def test_unrelated_titles_stay_apart(self):
        g = self.groups(["New benchmark for code generation", "EU passes new AI regulation", "GPU supply tightens again"])
        self.assertEqual(g, [[0], [1], [2]])

    def test_short_titles_only_merge_when_identical(self):
        self.assertEqual(self.groups(["AI news", "AI news"]), [[0, 1]])
        self.assertEqual(self.groups(["AI news", "AI update"]), [[0], [1]])

    def test_transitive_merge(self):
        g = self.groups([
            "Lab X unveils multimodal model Aurora with video understanding",
            "Lab X unveils multimodal model Aurora",
            "Lab X unveils Aurora multimodal model video understanding",
        ])
        self.assertEqual(g, [[0, 1, 2]])

    def test_fast_enough_for_a_few_hundred_items(self):
        import time
        titles = [f"Story number {i} about topic {i % 37} with detail {i * 7}" for i in range(400)]
        t0 = time.monotonic()
        self.groups(titles)
        self.assertLess(time.monotonic() - t0, 5)


if __name__ == "__main__":
    unittest.main()
