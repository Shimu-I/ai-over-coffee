import itertools
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from aoc import db
from aoc.config import load_config
from aoc.editorial import compose
from aoc.learning import library as lib

from helpers import ROOT

CFG = load_config(ROOT)
LEARNING = lib.load_learning(ROOT)
NOW = datetime(2026, 11, 25, 6, 0, tzinfo=timezone.utc)
NUMBERS = itertools.count(1)


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = db.init_db(Path(self.tmp.name) / "t.db")
        db.sync_sources(self.conn, [
            {"id": "lab", "name": "Lab Blog", "kind": "company", "reliability": 5},
            {"id": "press", "name": "Tech Press", "kind": "industry", "reliability": 3},
            {"id": "daily", "name": "AI Daily", "kind": "industry", "reliability": 3},
            {"id": "arxiv", "name": "arXiv cs.AI", "kind": "research", "reliability": 4},
        ])
        self.n = 0

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def add(self, source, title, summary="", hours=4, used=None):
        self.n += 1
        pub = (NOW - timedelta(hours=hours)).isoformat()
        self.conn.execute(
            "INSERT INTO articles(source_id,url,url_norm,title,summary,published_at,fetched_at,used_in_edition) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (source, f"https://x.test/{self.n}", f"https://x.test/{self.n}", title, summary, pub, pub, used))
        self.conn.commit()
        return self.n

    def select(self):
        return compose.select_stories(self.conn, CFG, NOW)

    def test_empty_database_gives_empty_selection(self):
        sel = self.select()
        self.assertEqual((sel.headlines, sel.research, sel.also), ([], [], []))

    def test_official_release_is_a_headline_with_extractive_summary_and_why(self):
        self.add("lab", "Acme Labs releases open-weights reasoning model Orion",
                 "Acme Labs today released Orion, an open-weights reasoning model. It is available now.")
        (s,) = self.select().headlines
        self.assertEqual(s.source, "Lab Blog")
        self.assertTrue(s.summary.startswith("Acme Labs today released Orion"))
        self.assertIn("Open releases", s.why)

    def test_promotional_and_minor_items_stay_off_the_front_page(self):
        self.add("lab", "Join our webinar about the new model release")
        self.add("press", "How a bakery uses spreadsheets")
        sel = self.select()
        self.assertEqual(sel.headlines, [])
        self.assertEqual(sel.also, [])

    def test_same_story_from_three_outlets_is_one_story_crediting_the_others(self):
        self.add("lab", "Acme Labs releases open-weights reasoning model Orion", "Official post. More here.")
        self.add("press", "Acme Labs releases Orion, an open-weights reasoning model")
        self.add("daily", "Acme Labs releases Orion open-weights reasoning model today")
        (s,) = self.select().headlines
        self.assertEqual(s.source, "Lab Blog")           # most reliable source leads
        self.assertEqual(s.also_covered_by, ["AI Daily", "Tech Press"])
        self.assertEqual(len(s.article_ids), 3)

    def test_papers_go_to_the_research_radar_not_the_front_page(self):
        papers = ["Scaling laws for sparse mixture models trained on limited data",
                  "A benchmark for evaluating long-context retrieval in language models",
                  "Efficient fine-tuning of vision transformers with low-rank adapters",
                  "Reward modelling from sparse human preference signals",
                  "Speculative decoding for faster inference in large language models"]
        for t in papers:
            self.add("arxiv", t, "We study this problem carefully. Results are promising.")
        sel = self.select()
        self.assertEqual(sel.headlines, [])
        self.assertEqual(len(sel.research), CFG["edition"]["research_max"])

    def test_already_printed_stories_and_their_follow_ups_are_not_repeated(self):
        self.add("lab", "Acme Labs releases open-weights reasoning model Orion", used="2026-11-24")
        self.add("press", "Acme Labs releases Orion, an open-weights reasoning model")  # follow-up coverage
        self.add("lab", "Globex releases new multimodal agent model Atlas today")
        titles = [s.title for s in self.select().headlines]
        self.assertEqual(titles, ["Globex releases new multimodal agent model Atlas today"])

    def test_stories_older_than_the_lookback_window_are_ignored(self):
        self.add("lab", "Old Labs releases open-weights reasoning model Relic", hours=100)
        self.assertEqual(self.select().headlines, [])

    def test_picture_captions_are_never_printed_as_summaries(self):
        self.add("lab", "Acme Labs releases open-weights reasoning model Orion", "Collage of 2026 research visuals, including a robot in a kitchen")
        (s,) = self.select().headlines
        self.assertEqual(s.summary, "")

    def test_round_ups_do_not_lead_the_paper(self):
        self.add("lab", "The latest AI model news we announced in November", hours=1)
        self.add("press", "Acme Labs releases open-weights reasoning model Orion", hours=6)
        self.assertTrue(self.select().headlines[0].title.startswith("Acme"))

    def test_front_page_is_varied_when_there_is_a_choice(self):
        for i, t in enumerate(["Alpha launches agent model Prism", "Beta launches chip for inference Quartz",
                               "Gamma unveils reasoning benchmark Ruby"]):
            self.add("lab", t, hours=1 + i)
        self.add("press", "Delta acquires robotics firm in billion deal", hours=5)
        self.add("daily", "Regulator publishes AI safety policy for models", hours=5)
        sources = [s.source for s in self.select().headlines]
        self.assertEqual(len(set(sources[:4])) >= 2, True, sources)

    def test_limits_and_ordering(self):
        titles = ["Alpha Lab releases open-weights vision model Prism",
                  "Beta Systems launches agent platform for enterprise workflows",
                  "Gamma AI unveils new reasoning benchmark results",
                  "Delta Chips announces inference accelerator for data centers",
                  "Epsilon Research introduces multimodal foundation model Helix",
                  "Zeta Cloud launches managed fine-tuning service for developers",
                  "Eta Robotics unveils humanoid control model trained in simulation",
                  "Theta Security releases open source red-teaming toolkit for models"]
        for i, t in enumerate(titles):
            self.add("lab", t, hours=2 + i)
        sel = self.select()
        self.assertEqual(len(sel.headlines), CFG["edition"]["headlines_max"])
        scores = [s.score for s in sel.headlines]
        self.assertEqual(scores, sorted(scores, reverse=True))


class CoverageTests(unittest.TestCase):
    @staticmethod
    def story(title, score, source="Press", topic="ml", kind="industry", world=False):
        n = next(NUMBERS)
        return compose.Story(title=title, source=source, url=f"https://x.test/{n}", published=NOW, summary="", why="w",
                             kind=kind, score=score, article_ids=[n], topic=topic, world=world)

    def test_topics(self):
        for title, src, want in [("Segmenting images of roads", "a", "vision"), ("Agents that use tools", "a", "agents"),
                                 ("Prompting language models", "a", "llm"), ("A humanoid learns to walk", "a", "robotics"),
                                 ("On convex bandits", "a", "ml"), ("On convex bandits", "arxiv_cs_cv", "vision")]:
            self.assertEqual(compose.topic_of(title, "", {src}), want, title)

    def test_every_main_research_topic_gets_its_best_paper(self):
        papers = [self.story(f"L{i}", 9 - i / 10, topic="llm") for i in range(6)]
        papers += [self.story("V", 2, topic="vision"), self.story("A", 3, topic="agents"), self.story("M", 1)]
        self.assertEqual([p.title for p in compose.pick_research(papers, 5)], ["L0", "L1", "A", "V", "M"])

    def test_a_missing_subject_takes_the_weakest_free_place(self):
        chosen = [self.story("a", 5), self.story("b", 4), self.story("only world story", 3, world=True)]
        nvidia = self.story("NVIDIA chip", 1)
        wants = [lambda s: "NVIDIA" in s.title, lambda s: s.world]
        got = compose.reserve(chosen, [*chosen, nvidia], [], wants)
        self.assertEqual([s.title for s in got], ["a", "only world story", "NVIDIA chip"])
        self.assertEqual(compose.reserve(chosen, chosen, [nvidia], wants), chosen)       # already on page 1

    def test_one_event_told_in_different_words_is_one_story_and_ranks_higher(self):
        score = compose.score_story(title="x model", summary="", reliability=3, published=NOW, n_sources=1, now=NOW)
        words = "amber basalt cobalt dune ember fjord garnet harbor indigo jasper kelp lagoon marble nickel opal".split()
        cands = [(self.story(f"{a} {b} {i}th", 5, source=f"S{i}"), score) for i, (a, b) in
                 enumerate((a, b) for a in words[:5] for b in words[5:11])]
        cands += [(self.story("Hackers steal Gemini source code in Christmas breach", 6, source="One"), score),
                  (self.story("Alphabet calls Gemini code theft by hackers material", 5, source="Two"), score)]
        out = compose.merge_events(cands, [])
        theft = [s for s, _ in out if "Gemini" in s.title]
        self.assertEqual(len(theft), 1)
        self.assertEqual((theft[0].also_covered_by, theft[0].score, len(theft[0].article_ids)), (["Two"], 7, 2))
        again = compose.merge_events(cands, ["Hackers steal Gemini source code in Christmas breach"])
        self.assertFalse([s for s, _ in again if "Gemini" in s.title])


class ComposeTests(unittest.TestCase):
    def test_concept_follows_the_news_and_lists_are_complete(self):
        s = compose.Story(title="Lab unveils reasoning model with chain-of-thought and test-time compute", source="Lab",
                          url="https://x.test/1", published=NOW, summary="It reasons step by step.", why="w", kind="company",
                          article_ids=[1, 2])
        sel = compose.Selection([s], [], [])
        ed = compose.compose_edition(sel, LEARNING, CFG, date(2026, 11, 25), None, "real", compose.LIMIT_STEPS[0])
        self.assertEqual(ed.concept.id, "reasoning-models")
        self.assertEqual(ed.concept_seen_in, s.title)
        self.assertEqual(len(ed.todo), 10)
        self.assertEqual(len(ed.study), 5)
        self.assertEqual(ed.used_article_ids, [1, 2])
        self.assertFalse(ed.quiet)

    def test_limits_trim_what_is_shown_and_what_counts_as_used(self):
        stories = [compose.Story(title=f"Story {i} releases model", source="S", url=f"https://x.test/{i}", published=NOW,
                                 summary="A long first sentence that goes on. Another sentence follows it here.", why="w",
                                 kind="company", article_ids=[i]) for i in range(5)]
        ed = compose.compose_edition(compose.Selection(stories, [], []), LEARNING, CFG, date(2026, 11, 25), None, "real",
                                     compose.Limits(3, 1, 0, 40))
        self.assertEqual(len(ed.headlines), 3)
        self.assertEqual(ed.used_article_ids, [0, 1, 2])   # unseen stories are not marked as used
        self.assertTrue(all(len(h.summary) <= 40 for h in ed.headlines))

    def test_quiet_when_no_headlines(self):
        ed = compose.compose_edition(compose.Selection([], [], []), LEARNING, CFG, date(2026, 11, 25), None, "real",
                                     compose.LIMIT_STEPS[0])
        self.assertTrue(ed.quiet)
        self.assertEqual(ed.used_article_ids, [])


if __name__ == "__main__":
    unittest.main()
