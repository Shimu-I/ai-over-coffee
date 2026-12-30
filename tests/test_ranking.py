import unittest
from datetime import datetime, timedelta, timezone

from aoc.ranking.score import eligible_for_headlines, score_story

NOW = datetime(2026, 11, 25, 6, 0, tzinfo=timezone.utc)


def sc(title, summary="", rel=5, hours=6, n=1):
    return score_story(title=title, summary=summary, reliability=rel,
                       published=NOW - timedelta(hours=hours), n_sources=n, now=NOW)


class RankingTests(unittest.TestCase):
    def test_official_fresh_model_release_is_a_headline(self):
        s = sc("Acme releases open-weights reasoning model Orion")
        self.assertTrue(eligible_for_headlines(s, 5.0))
        self.assertIn("open release", s.positive_hits)

    def test_minor_press_piece_is_not(self):
        s = sc("How a bakery uses spreadsheets", rel=3)
        self.assertFalse(eligible_for_headlines(s, 5.0))

    def test_promotional_and_clickbait_never_qualify(self):
        for title in ("Join our webinar on the new model release", "You won't believe this model launch",
                      "Top 10 AI deals this week"):
            s = sc(title)
            self.assertTrue(s.strong_negative, title)
            self.assertFalse(eligible_for_headlines(s, 0.0), title)

    def test_coverage_raises_score(self):
        one = sc("Lab launches new agent model", rel=3, n=1)
        three = sc("Lab launches new agent model", rel=3, n=3)
        self.assertGreater(three.total, one.total + 1.5)

    def test_recency_decays(self):
        fresh = sc("Lab launches new model", hours=2)
        old = sc("Lab launches new model", hours=60)
        self.assertGreater(fresh.total, old.total + 1.5)

    def test_speculation_is_penalised(self):
        plain = sc("Lab launches new model")
        spec = sc("Lab could launch new model, reportedly")
        self.assertLess(spec.total, plain.total)

    def test_parts_add_up_and_are_inspectable(self):
        s = sc("Lab launches new model")
        self.assertAlmostEqual(sum(s.parts.values()), s.total, places=1)
        self.assertEqual(set(s.parts), {"source", "recency", "coverage", "keywords", "penalties"})

    def test_keyword_total_is_capped(self):
        s = sc("Open-source GPT model launch: research benchmark, policy, funding, chips")
        self.assertLessEqual(s.parts["keywords"], 3.0)


if __name__ == "__main__":
    unittest.main()
