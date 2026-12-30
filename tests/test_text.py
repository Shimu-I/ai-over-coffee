import unittest

from aoc.processing import text


class TextTests(unittest.TestCase):
    def test_clean_strips_html_entities_and_boilerplate(self):
        raw = "<p>Hello &amp; welcome to <b>AI</b>.</p><p>The post Foo appeared first on Bar.</p>"
        self.assertEqual(text.clean_text(raw), "Hello & welcome to AI .")

    def test_clean_arxiv_prefix(self):
        raw = "arXiv:2401.00001v1 Announce Type: new Abstract: We study scaling of models."
        self.assertEqual(text.clean_text(raw), "We study scaling of models.")

    def test_clean_removes_scripts_and_control_chars(self):
        self.assertEqual(text.clean_text("a<script>evil()</script>b\u200b"), "a b")

    def test_sentences_respect_abbreviations(self):
        s = text.split_sentences("The U.S. government acted. Dr. Smith agreed. It is done.")
        self.assertEqual(len(s), 3)
        self.assertTrue(s[0].startswith("The U.S."))

    def test_extractive_summary_uses_whole_sentences_only(self):
        src = "Alpha model released today with new features. It scores higher on tests. A third sentence follows here. A fourth one."
        out = text.extractive_summary(src, max_chars=100, max_sentences=3)
        self.assertTrue(out.startswith("Alpha model released today"))
        self.assertTrue(out.endswith("."))
        self.assertIn(out, src)  # never rewritten
        self.assertEqual(text.extractive_summary(""), "")
        self.assertEqual(text.extractive_summary("Hi."), "")

    def test_shorten_adds_ellipsis_only_when_cut(self):
        self.assertEqual(text.shorten("short", 20), "short")
        out = text.shorten("one two three four five six", 14)
        self.assertTrue(out.endswith("…"))
        self.assertLessEqual(len(out), 14)

    def test_normalize_url_removes_tracking_and_variants(self):
        a = text.normalize_url("http://www.Example.com/post/?utm_source=x&b=2&a=1#frag")
        b = text.normalize_url("https://example.com/post?a=1&b=2")
        self.assertEqual(a, b)
        self.assertEqual(text.normalize_url("https://arxiv.org/abs/2401.00001v3"),
                         text.normalize_url("https://arxiv.org/pdf/2401.00001v1"))
        self.assertEqual(text.normalize_url("https://x.test/"), "https://x.test/")

    def test_tokens_drop_stopwords_and_stem_plurals(self):
        self.assertEqual(text.tokens("The new Models are here"), {"model", "here"})

    def test_parse_date_formats(self):
        self.assertIsNotNone(text.parse_date("Mon, 01 Jan 2024 10:00:00 +0000"))
        self.assertIsNotNone(text.parse_date("2024-05-01T10:00:00Z"))
        self.assertIsNone(text.parse_date("not a date"))
        self.assertIsNone(text.parse_date(""))

    def test_closing_quotes_survive_and_cut_off_sentences_do_not(self):
        t = text.extractive_summary('Critics described the inspection feature as "spyware." The company then removed the whole module, among')
        self.assertEqual(t, 'Critics described the inspection feature as "spyware."')
        self.assertEqual(text.extractive_summary("The chipmaker has invested in neoclouds such as Volta, and"),
                         "The chipmaker has invested in neoclouds such as Volta, and…")

    def test_picture_captions_are_recognised_and_real_summaries_are_not(self):
        for cap in ("Animated 2026 roundup banner cycling headlines across nine topics",
                    "Gemini Titanium logo on a metallic blue background",
                    "Curved arc highlighting models above cards for Gemini Titanium on light blue."):
            self.assertTrue(text.is_image_caption(cap), cap)
        for real in ("The new image model is available in the API today.", "We release an open-weights model for code.",
                     "Researchers trained a picture classifier on satellite data and found three new sites."):
            self.assertFalse(text.is_image_caption(real), real)


if __name__ == "__main__":
    unittest.main()
