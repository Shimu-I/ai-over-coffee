import gzip
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from aoc.collectors import feeds

RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:content="http://purl.org/rss/1.0/modules/content/">
<channel><title>T</title>
<item><title>Acme &amp; Co launch model</title><link>https://example.com/a</link>
<description>&lt;p&gt;Acme launched a model today. It is fast.&lt;/p&gt;</description>
<dc:creator>Ann</dc:creator><pubDate>Mon, 01 Jan 2024 10:00:00 +0000</pubDate></item>
<item><title>No link here</title><description>skip me</description></item>
<item><title>Guid link</title><guid isPermaLink="true">https://example.com/g</guid>
<content:encoded><![CDATA[<p>Body text of guid item.</p>]]></content:encoded></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>A</title>
<entry><title>Atom entry</title><link rel="self" href="https://example.com/self"/>
<link rel="alternate" href="https://example.com/alt"/><summary>Atom summary.</summary>
<published>2024-05-01T10:00:00Z</published><author><name>Bob</name></author></entry></feed>"""

RDF = b"""<?xml version="1.0"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns="http://purl.org/rss/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/">
<item><title>RDF item</title><link>https://example.com/r</link><dc:date>2024-02-02T00:00:00Z</dc:date></item></rdf:RDF>"""

BAD_ENTITY = b"""<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>Caf&eacute; &nbsp;news &copy; 2024</title><link>https://example.com/e</link></item></channel></rss>"""


class ParseTests(unittest.TestCase):
    def test_rss(self):
        items = feeds.parse_feed(RSS)
        self.assertEqual([i.url for i in items], ["https://example.com/a", "https://example.com/g"])
        self.assertEqual(items[0].title, "Acme & Co launch model")
        self.assertEqual(items[0].summary, "Acme launched a model today. It is fast.")
        self.assertEqual(items[0].author, "Ann")
        self.assertIsNotNone(items[0].published)
        self.assertEqual(items[1].summary, "Body text of guid item.")

    def test_atom_prefers_alternate_link(self):
        (item,) = feeds.parse_feed(ATOM)
        self.assertEqual(item.url, "https://example.com/alt")
        self.assertEqual(item.author, "Bob")
        self.assertEqual(item.published.year, 2024)

    def test_rdf(self):
        (item,) = feeds.parse_feed(RDF)
        self.assertEqual(item.title, "RDF item")

    def test_undeclared_html_entities_are_recovered(self):
        (item,) = feeds.parse_feed(BAD_ENTITY)
        self.assertIn("Café", item.title)
        self.assertIn("©", item.title)

    def test_garbage_and_wrong_format_raise(self):
        with self.assertRaises(feeds.FeedParseError):
            feeds.parse_feed(b"this is not xml <<<")
        with self.assertRaises(feeds.FeedParseError):
            feeds.parse_feed(b"<html><body>hi</body></html>")


class Handler(BaseHTTPRequestHandler):
    hits = {"flaky": 0}

    def do_GET(self):
        p = self.path
        if p == "/rss":
            if self.headers.get("If-None-Match") == '"v1"':
                self.send_response(304); self.end_headers(); return
            body = RSS
            self.send_response(200); self.send_header("ETag", '"v1"')
        elif p == "/gz":
            body = gzip.compress(RSS)
            self.send_response(200); self.send_header("Content-Encoding", "gzip")
        elif p == "/flaky":
            Handler.hits["flaky"] += 1
            if Handler.hits["flaky"] == 1:
                self.send_response(503); self.end_headers(); return
            body = RSS
            self.send_response(200)
        elif p == "/missing":
            self.send_response(404); self.end_headers(); return
        else:
            self.send_response(500); self.end_headers(); return
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class FetchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close()

    def test_fetch_and_conditional_get(self):
        r = feeds.fetch_feed(self.base + "/rss", timeout=5)
        self.assertEqual(r.status, 200)
        self.assertEqual(r.etag, '"v1"')
        r2 = feeds.fetch_feed(self.base + "/rss", etag=r.etag, timeout=5)
        self.assertTrue(r2.not_modified)
        self.assertIsNone(r2.error)

    def test_gzip_is_decoded(self):
        r = feeds.fetch_feed(self.base + "/gz", timeout=5)
        self.assertEqual(len(feeds.parse_feed(r.body)), 2)

    def test_one_retry_on_5xx(self):
        r = feeds.fetch_feed(self.base + "/flaky", timeout=5, retries=1, sleep=lambda s: None)
        self.assertEqual(r.status, 200)

    def test_404_is_not_retried_and_reported(self):
        r = feeds.fetch_feed(self.base + "/missing", timeout=5, sleep=lambda s: None)
        self.assertEqual((r.status, r.error), (404, "HTTP 404"))

    def test_unreachable_reports_error(self):
        r = feeds.fetch_feed("http://127.0.0.1:9/x", timeout=2, retries=0)
        self.assertIsNone(r.status)
        self.assertTrue(r.error)

    def test_hugging_face_daily_papers_become_arxiv_items(self):
        body = (b'[{"paper": {"id": "2612.46239", "title": "Cast: Serving", "summary": "Agents repeat work.", '
                b'"submittedOnDailyAt": "2026-12-30T00:00:00.000Z", "authors": [{"name": "A B"}]}}, {"paper": {"id": "../x", "title": "Bad"}}]')
        (item,) = feeds.parse_feed(body)
        self.assertEqual((item.url, item.author), ("https://arxiv.org/abs/2612.46239", "A B"))
        self.assertEqual(item.published.isoformat(), "2026-12-30T00:00:00+00:00")
        with self.assertRaises(feeds.FeedParseError):
            feeds.parse_feed(b'[{"nope": 1}]')


if __name__ == "__main__":
    unittest.main()
