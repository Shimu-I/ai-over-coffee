import json
import re
import unittest
from types import SimpleNamespace

from aoc.notebook import is_moment

from helpers import ROOT


class YearsTests(unittest.TestCase):
    def test_the_list_is_complete_in_order_and_has_every_year(self):
        items = json.loads((ROOT / "site" / "timeline.json").read_text(encoding="utf-8"))
        for e in items:
            self.assertEqual(set(e), {"when", "kind", "title", "by", "url", "why"})
            self.assertRegex(e["when"], r"^20\d\d(-(0[1-9]|1[0-2]))?$")
            self.assertTrue(e["url"].startswith("https://") and e["title"] and e["by"], e)
            self.assertTrue(e["why"].endswith((".", "?")) and len(e["why"]) < 120, e)
        self.assertEqual([e["when"] for e in items], sorted(e["when"] for e in items))
        years = {e["when"][:4] for e in items}
        self.assertEqual(years & {str(y) for y in range(2010, 2027)}, {str(y) for y in range(2010, 2027)})
        self.assertEqual(len({(e["url"], e["title"]) for e in items}), len(items))

    def test_new_models_and_widely_told_news_are_added_by_themselves(self):
        def story(source, title, others=()):
            return SimpleNamespace(source=source, title=title, also_covered_by=list(others))
        for yes in (story("OpenAI", "Introducing GPT\u20117 Astra"), story("Anthropic", "Claude Opus 6"), story("Google DeepMind", "Introducing Gemini 5"),
                    story("A paper", "Court rules on AI training", ["B", "C", "D"])):
            self.assertTrue(is_moment(yes), yes.title)
        for no in (story("OpenAI", "GPT-7 System Card"), story("OpenAI", "How a bank uses GPT-7"), story("A paper", "Claude Opus 6 is here"),
                   story("Anthropic", "Our 2027 plans"), story("A paper", "Court rules on AI training", ["B"])):
            self.assertFalse(is_moment(no), no.title)

    def test_the_page_and_the_database_agree(self):
        app, sql = (ROOT / "site" / "app.js").read_text(encoding="utf-8"), (ROOT / "notebook" / "schema.sql").read_text(encoding="utf-8")
        for name in set(re.findall(r'(?:rpc|soft)\("(nb_\w+)"', app)):
            self.assertIn(f"function public.{name}(", sql)


if __name__ == "__main__":
    unittest.main()
