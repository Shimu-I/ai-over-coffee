"""Text helpers: HTML cleaning, extractive summaries, URL normalisation, tokens."""

from __future__ import annotations

import html
import re
import unicodedata
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_SCRIPT_RE = re.compile(r"<(script|style)\b.*?</\1>", re.I | re.S)
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\u200b-\u200f\u2028\u2029\ufeff]")

# Boilerplate that feeds append to every item.
_BOILERPLATE = [
    re.compile(r"\s*The (?:post|article) .{0,250}? appeared first on .{0,120}?\.?\s*$", re.I),
    re.compile(r"\s*(Continue reading|Read more|Read the full (?:story|article)|Learn more)\b.{0,80}$", re.I),
    re.compile(r"\s*\[(?:…|\.\.\.|&#8230;)\]\s*$"),
    re.compile(r"^\s*arXiv:\S+\s+Announce Type:\s*[\w-]+\s*Abstract:\s*", re.I),
]

_ABBREV = ("U.S.", "U.K.", "E.U.", "e.g.", "i.e.", "vs.", "Inc.", "Ltd.", "Corp.", "Co.",
           "Dr.", "Mr.", "Mrs.", "Ms.", "No.", "St.", "approx.", "etc.", "Fig.", "al.")

_TRACKING = {"fbclid", "gclid", "ref", "ref_src", "source", "mc_cid", "mc_eid", "igshid",
             "_hsenc", "_hsmi", "mkt_tok", "cmpid", "ncid", "sr_share"}

STOPWORDS = frozenset("""
a an the and or but if of to in on at by for with from as is are was were be been being it its this that
these those new how why what when who will can could may might says say said about into over after before
more most less than then their there them they you your we our us not no yes up down out off via per vs
today now first latest announces announced introducing introduces launches launched releases released
""".split())


# Some feeds put the picture's alt text where the summary belongs. Printing it would be nonsense.
_CAPTION_START = re.compile(
    r"^(?:an?\s+|the\s+)?(?:[\w-]+\s+){0,3}?(?:animation|animated|collage|illustration|graphic|banner|logo|screenshot|"
    r"photo(?:graph)?|image|picture|rendering|infographic|thumbnail)\b", re.I)
_CAPTION_SCENE = re.compile(
    r"\b(?:on|over|against|with)\s+(?:an?\s+)?(?:[\w-]+\s+){0,3}(?:background|backdrop|grid of|"
    r"blue|green|white|black|gr[ae]y|purple|pink|yellow|orange|red)\b", re.I)

# Captions name things; sentences about image models and the like say something with a verb.
_VERB = re.compile(r"\b(?:is|are|was|were|has|have|had|can|will|we|you|it|they|lets?|helps?|trained|found)\b", re.I)


def is_image_caption(text: str) -> bool:
    """True when a feed's 'summary' describes its picture instead of the story."""
    text = (text or "").strip()
    if not text or len(split_sentences(text)) > 2 or len(text) > 260 or _VERB.search(text):
        return False
    if _CAPTION_START.search(text):
        return True
    return not text.endswith((".", "!", "?")) and bool(_CAPTION_SCENE.search(text)) or bool(
        re.search(r"\bon (?:light|dark|pale|deep) (?:blue|green|gr[ae]y|purple|pink|red)\.?$", text, re.I))


def usable_summary(title: str, text: str) -> str:
    """The feed's summary, or '' when it is only a picture caption or repeats the headline."""
    text = clean_text(text)
    if is_image_caption(text):
        return ""
    if len(text) < 80 and tokens(text) <= tokens(title):
        return ""
    return text


def clean_text(raw: str | None) -> str:
    """Strip HTML, decode entities, remove feed boilerplate, collapse whitespace."""
    if not raw:
        return ""
    text = _SCRIPT_RE.sub(" ", raw)
    text = re.sub(r"</(p|div|li|h\d|br)\s*>|<br\s*/?>", " ", text, flags=re.I)
    text = _TAG_RE.sub(" ", text)
    text = html.unescape(text)
    text = _CTRL_RE.sub("", text).replace("\xa0", " ")
    text = _WS_RE.sub(" ", text).strip()
    for pat in _BOILERPLATE:
        text = pat.sub("", text).strip()
    return text


def split_sentences(text: str) -> list[str]:
    if not text:
        return []
    protected = text
    for i, ab in enumerate(_ABBREV):
        protected = protected.replace(ab, ab.replace(".", f"\u0001{i}\u0001"))
    parts = re.sub(r"([.!?][\"'”’)]*)\s+(?=[\"“‘(]?[A-Z0-9])", "\\1\u0002", protected).split("\u0002")
    out = []
    for part in parts:
        part = re.sub(r"\u0001\d+\u0001", ".", part).strip()
        if part:
            out.append(part)
    return out


def shorten(text: str, limit: int) -> str:
    """Cut at a word boundary, adding an ellipsis only if something was removed."""
    text = text.strip()
    if len(text) <= limit:
        return text
    cut = text[: max(1, limit - 1)]
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(" ,;:-–—") + "…"


def extractive_summary(text: str, max_chars: int = 420, max_sentences: int = 3) -> str:
    """Whole sentences from the start of the source text, never rewritten.
    Returns '' when there is nothing usable."""
    text = clean_text(text)
    chosen: list[str] = []
    total = 0
    for sent in split_sentences(text):
        if len(sent) < 25 and not chosen:
            continue
        if chosen and total + len(sent) + 1 > max_chars:
            break
        chosen.append(sent)
        total += len(sent) + 1
        if len(chosen) >= max_sentences:
            break
    if not chosen:
        return ""
    if not re.search(r"[.!?…][\"'”’)]*$", chosen[-1]):   # the feed itself was cut off mid-sentence
        if len(chosen) > 1:
            chosen.pop()
        else:
            chosen[-1] = chosen[-1].rstrip(" ,;:-–—") + "…"
    summary = " ".join(chosen)
    return shorten(summary, max_chars) if len(summary) > max_chars else summary


def normalize_url(url: str) -> str:
    """Canonical form used to recognise the same page: no tracking, no fragment, no www."""
    url = (url or "").strip()
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    port = f":{parts.port}" if parts.port and parts.port not in (80, 443) else ""
    path = re.sub(r"/{2,}", "/", parts.path or "/")
    if host.endswith("arxiv.org"):
        path = re.sub(r"(/(?:abs|pdf)/[^/]+?)v\d+(\.pdf)?$", r"\1", path)
        path = re.sub(r"\.pdf$", "", path).replace("/pdf/", "/abs/")
    if len(path) > 1:
        path = path.rstrip("/")
    query = [
        (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=False)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING
    ]
    query.sort()
    return urlunsplit(("https", host + port, path, urlencode(query), ""))


def tokens(title: str) -> set[str]:
    """Lower-case content words for similarity, lightly stemmed."""
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    out = set()
    for w in re.findall(r"[a-z0-9][a-z0-9.+-]*", ascii_title.lower()):
        w = w.strip(".+-")
        if len(w) < 2 or w in STOPWORDS:
            continue
        if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.add(w)
    return out


def parse_date(text: str | None) -> datetime | None:
    text = (text or "").strip()
    if not text:
        return None
    dt = None
    try:
        dt = parsedate_to_datetime(text)
    except (TypeError, ValueError, IndexError):
        pass
    if dt is None:
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)
