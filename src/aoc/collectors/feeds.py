"""Fetch and parse RSS 2.0 / RSS 1.0 / Atom feeds with the standard library only."""

from __future__ import annotations

import gzip
import html
import json
import os
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urldefrag, urlsplit

from ..processing.text import clean_text, parse_date

MAX_BYTES = 6_000_000
_BAD_ENTITY = re.compile(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)([A-Za-z][A-Za-z0-9]{1,31});")
_XML_BAD_CHARS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f]")


class FeedParseError(Exception):
    pass


@dataclass
class FeedItem:
    title: str
    url: str
    summary: str
    author: str
    published: datetime | None


@dataclass
class FetchResult:
    status: int | None
    body: bytes
    etag: str | None
    last_modified: str | None
    error: str | None
    elapsed: float
    not_modified: bool = False


def user_agent() -> str:
    contact = os.environ.get("AOC_CONTACT", "").strip()
    return f"AIOverCoffee/0.1 (personal newsletter reader{'; ' + contact if contact else ''})"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if isinstance(tag, str) else ""


def _fix_entities(text: str) -> str:
    def repl(m: re.Match) -> str:
        char = html.unescape(m.group(0))
        return char if char != m.group(0) else m.group(0).replace("&", "&amp;")
    return _BAD_ENTITY.sub(repl, text)


def _to_root(body: bytes) -> ET.Element:
    try:
        return ET.fromstring(body)
    except ET.ParseError:
        pass
    text = body.decode("utf-8", "replace").lstrip("\ufeff")
    text = _XML_BAD_CHARS.sub("", _fix_entities(text))
    text = re.sub(r"^<\?xml[^>]*\?>", "", text.lstrip())
    try:
        return ET.fromstring(text)
    except ET.ParseError as exc:
        raise FeedParseError(f"not valid XML: {exc}") from exc


def _child_text(el: ET.Element, *names: str) -> str:
    wanted = {n.lower() for n in names}
    for child in el:
        if _local(child.tag) in wanted:
            txt = "".join(child.itertext()).strip() if len(child) else (child.text or "").strip()
            if txt:
                return txt
    return ""


def _atom_link(el: ET.Element) -> str:
    best = ""
    for child in el:
        if _local(child.tag) != "link":
            continue
        href = child.attrib.get("href", "").strip()
        rel = child.attrib.get("rel", "alternate")
        if href and rel == "alternate":
            return href
        if href and not best:
            best = href
    return best


def _parse_daily_papers(body: bytes) -> list[FeedItem]:
    """Hugging Face's public daily-papers list (JSON). Links point at arXiv, so a paper that is also
    in an arXiv feed becomes one story seen by two sources, which lifts it in the ranking."""
    try:
        rows = json.loads(body)
        items = []
        for row in rows:
            paper = row["paper"]
            pid, title = str(paper["id"]), clean_text(paper.get("title") or row.get("title"))
            if not title or not re.fullmatch(r"\d{4}\.\d{4,5}", pid):
                continue
            authors = [a.get("name", "") for a in paper.get("authors") or [] if a.get("name")]
            items.append(FeedItem(
                title=title, url=f"https://arxiv.org/abs/{pid}", summary=clean_text(paper.get("summary")),
                author=", ".join(authors[:3]) + (" et al." if len(authors) > 3 else ""),
                published=parse_date(paper.get("submittedOnDailyAt") or row.get("publishedAt"))))
        return items
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise FeedParseError(f"not a daily-papers list: {exc}") from exc


def parse_feed(body: bytes) -> list[FeedItem]:
    if body.lstrip()[:1] == b"[":
        return _parse_daily_papers(body)
    root = _to_root(body)
    kind = _local(root.tag)
    if kind not in ("rss", "rdf", "feed"):
        raise FeedParseError(f"not an RSS/Atom feed (root element <{kind}>)")
    items: list[FeedItem] = []
    for el in root.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        title = clean_text(_child_text(el, "title"))
        if kind == "feed":
            url = _atom_link(el)
        else:
            url = _child_text(el, "link")
            if not url:
                guid = _child_text(el, "guid", "id")
                url = guid if guid.startswith(("http://", "https://")) else ""
        url = url.strip()
        if not title or not url.startswith(("http://", "https://")):
            continue
        summary_candidates = [
            _child_text(el, "description"),
            _child_text(el, "summary"),
            _child_text(el, "encoded", "content"),
        ]
        summary = clean_text(next((s for s in summary_candidates if s), ""))
        author = clean_text(_child_text(el, "creator", "author", "name"))
        if not author:
            for child in el:
                if _local(child.tag) == "author":
                    author = clean_text(_child_text(child, "name"))
        published = None
        for name in ("pubdate", "published", "date", "updated"):
            published = parse_date(_child_text(el, name))
            if published:
                break
        items.append(FeedItem(title=title, url=url, summary=summary, author=author, published=published))
    return items


# ---- options written after '#' in a feed_url -------------------------------------------
#   https://site/feed#ai             a general feed: keep only the stories about AI
#   https://site/sitemap.xml#/news/  no feed: read the pages under /news/ that the site's own
#                                    sitemap lists as recent (title, description and date only)

INDEX_DAYS = 14          # how recently a page must have changed to be looked at
INDEX_PAGES = 10         # and how many of them, newest first

_AI = re.compile(
    r"\b(?:AI|A\.I\.|AGI|LLMs?|VLMs?|GPUs?|(?i:artificial intelligence|gen(?:erative)?[- ]?ai|machine[- ]learning|"
    r"deep[- ]learning|neural net\w*|language models?|foundation models?|computer vision|chatbots?|chatgpt|gpt-?\d\S*|openai|"
    r"anthropic|deepseek|deepmind|qwen|nvidia|hugging ?face|mistral|robotaxis?|humanoids?|agentic|embodied))\b")


def about_ai(item: FeedItem) -> bool:
    """In the headline, or at least twice in the opening lines: one passing mention is not a story."""
    return bool(_AI.search(item.title)) or len(_AI.findall(item.summary[:500])) >= 2


def parse_source(body: bytes, url: str) -> list[FeedItem]:
    items = parse_feed(body)
    return [i for i in items if about_ai(i)] if urldefrag(url).fragment == "ai" else items


def _page_date(url: str, text: str) -> datetime | None:
    for pat in (r'<meta[^>]*published_time"[^>]*content="([^"]+)"', r'"datePublished"\s*:\s*"([^"]+)"'):
        if (m := re.search(pat, text)) and (found := parse_date(m.group(1))):
            return found
    m = re.search(r"news(\d\d)(\d\d)(\d\d)/?$", url)             # DeepSeek dates its addresses: news261214
    return parse_date("20{}-{}-{}".format(*m.groups())) if m else None


def _meta(text: str, name: str) -> str:
    for tag in re.findall(r"<meta\b[^>]*>", text):
        if f'"og:{name}"' in tag and (m := re.search(r'content="([^"]*)"', tag)):
            return clean_text(html.unescape(m.group(1)))
    return ""


def _fetch_index(url: str, prefix: str, timeout: float, retries: int, now: datetime) -> FetchResult:
    got = fetch_feed(url, timeout=timeout, retries=retries)
    if got.error:
        return got
    try:
        root = _to_root(got.body)
    except FeedParseError as exc:
        got.error = f"sitemap: {exc}"
        return got
    listed, recent = 0, []
    host = urlsplit(url).netloc
    for el in root.iter():
        if _local(el.tag) != "url":
            continue
        loc = _child_text(el, "loc")
        parts = urlsplit(loc)
        if parts.netloc != host or not parts.path.startswith(prefix) or parts.path == prefix:
            continue
        listed += 1
        changed = parse_date(_child_text(el, "lastmod")) or _page_date(loc, "")
        if changed and now - changed <= timedelta(days=INDEX_DAYS):
            recent.append((changed, loc))
    if not listed:
        got.error = f"sitemap lists no pages under {prefix}"
        return got
    recent = sorted(recent, reverse=True)[:INDEX_PAGES]
    rss = ET.Element("rss")
    failed = 0
    for _, loc in recent:
        page = fetch_feed(loc, timeout=timeout, retries=0)
        if page.error:
            failed += 1
            continue
        text = page.body.decode("utf-8", "replace")
        title, when = _meta(text, "title"), _page_date(loc, text)
        if not title or not when:                # no date of its own: it may be an old page that was edited
            continue
        item = ET.SubElement(rss, "item")
        for tag, value in (("title", re.split(r" [|\\] ", title)[0]), ("link", loc),
                           ("description", _meta(text, "description")), ("pubDate", when.isoformat())):
            ET.SubElement(item, tag).text = _XML_BAD_CHARS.sub("", value)
    if recent and failed == len(recent):
        got.error = "the sitemap answered but none of its pages did"
    got.body, got.etag, got.last_modified = ET.tostring(rss), None, None
    return got


def fetch_source(url: str, etag: str | None = None, last_modified: str | None = None, timeout: float = 12,
                 retries: int = 1, now: datetime | None = None) -> FetchResult:
    """fetch_feed, plus the '#' options above."""
    base, option = urldefrag(url)
    if option.startswith("/"):
        return _fetch_index(base, option, timeout, retries, now or datetime.now(timezone.utc))
    return fetch_feed(base, etag, last_modified, timeout, retries)


def fetch_feed(
    url: str,
    etag: str | None = None,
    last_modified: str | None = None,
    timeout: float = 12,
    retries: int = 1,
    sleep=time.sleep,
) -> FetchResult:
    """GET with conditional headers. Retries once on network errors and 5xx."""
    headers = {
        "User-Agent": user_agent(),
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.5",
        "Accept-Encoding": "gzip",
    }
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified

    attempt = 0
    t0 = time.monotonic()
    while True:
        attempt += 1
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read(MAX_BYTES)
                if resp.headers.get("Content-Encoding", "").lower() == "gzip":
                    raw = gzip.decompress(raw)
                return FetchResult(resp.status, raw, resp.headers.get("ETag"),
                                   resp.headers.get("Last-Modified"), None, time.monotonic() - t0)
        except urllib.error.HTTPError as exc:
            if exc.code == 304:
                return FetchResult(304, b"", etag, last_modified, None, time.monotonic() - t0, not_modified=True)
            transient = exc.code >= 500 or exc.code == 429
            if transient and attempt <= retries:
                sleep(1.5)
                continue
            return FetchResult(exc.code, b"", None, None, f"HTTP {exc.code}", time.monotonic() - t0)
        except Exception as exc:  # noqa: BLE001 - every network failure becomes data
            if attempt <= retries:
                sleep(1.5)
                continue
            msg = f"{type(exc).__name__}: {exc}"
            return FetchResult(None, b"", None, None, msg[:300], time.monotonic() - t0)
