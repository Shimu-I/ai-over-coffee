"""Choose the day's stories and assemble an Edition. No LLM: rules and templates only."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

from ..learning import library as lib
from ..learning import puzzle as pz
from ..processing.dedupe import Item, cluster
from ..processing.text import extractive_summary, shorten
from ..ranking.score import eligible_for_headlines, score_story


@dataclass
class Story:
    title: str
    source: str
    url: str
    published: datetime | None
    summary: str
    why: str
    kind: str                      # company | research | industry
    score: float = 0.0
    article_ids: list[int] = field(default_factory=list)
    also_covered_by: list[str] = field(default_factory=list)
    author: str = ""


@dataclass
class Selection:
    headlines: list[Story]
    research: list[Story]
    also: list[Story]


@dataclass
class Limits:
    headlines: int
    research: int
    also: int
    summary_chars: int


LIMIT_STEPS = [Limits(5, 3, 6, 420), Limits(4, 3, 4, 340), Limits(3, 2, 3, 260), Limits(3, 1, 0, 200)]


@dataclass
class Edition:
    day: date
    kind: str                      # real | preview | sample
    issue_no: int | None
    publication: str
    tagline: str
    headlines: list[Story]
    research: list[Story]
    also: list[Story]
    concept: lib.Concept
    concept_seen_in: str | None
    study: list[lib.Concept]
    todo: list[str]
    puzzle: pz.Puzzle
    quiz: dict[str, str]
    quiet: bool
    used_article_ids: list[int]


WHY = {
    "open": "Open releases let anyone inspect, run and build on the work, which tends to speed up the whole field.",
    "policy": "Rules and safety practices shape how AI is built, tested and deployed, so they reach everyone downstream.",
    "business": "Deals and funding show where money and talent are flowing, which often hints at where the field is heading.",
    "compute": "Compute is the bottleneck for AI. Cheaper or faster hardware changes what is practical to train and run.",
    "research": "Research results are early evidence. The idea matters more than the headline number until others reproduce it.",
    "model": "Advances in models and agents change what software can do on its own and what builders can ship.",
    "company": "Announcements straight from the source are the most reliable way to see what labs are actually shipping.",
    "industry": "Coverage from several outlets helps separate real shifts from noise. Check the original source.",
}


def why_it_matters(kind: str, hits: list[str]) -> str:
    h = set(hits)
    if "open release" in h:
        return WHY["open"]
    if "policy/safety" in h:
        return WHY["policy"]
    if "business" in h:
        return WHY["business"]
    if "compute" in h:
        return WHY["compute"]
    if kind == "research" or "research" in h:
        return WHY["research"]
    if h & {"model/capability", "known model family", "announcement"}:
        return WHY["model"]
    return WHY["company"] if kind == "company" else WHY["industry"]


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def select_stories(conn: sqlite3.Connection, cfg: dict[str, Any], now: datetime | None = None) -> Selection:
    now = now or datetime.now(timezone.utc)
    ed = cfg["edition"]
    lookback = timedelta(hours=int(ed["lookback_hours"]))
    anchor_window = lookback + timedelta(hours=72)
    since = (now - anchor_window).isoformat()

    rows = conn.execute(
        """SELECT a.id, a.title, a.url, a.summary, a.author, a.published_at, a.fetched_at, a.used_in_edition,
                  a.source_id, s.name AS source_name, s.kind AS source_kind, s.reliability AS reliability
           FROM articles a JOIN sources s ON s.id = a.source_id
           WHERE COALESCE(a.published_at, a.fetched_at) >= ?""",
        (since,),
    ).fetchall()
    if not rows:
        return Selection([], [], [])

    seen: dict[int, set[str]] = {}
    for r in conn.execute("SELECT article_id, source_id FROM article_seen"):
        seen.setdefault(r["article_id"], set()).add(r["source_id"])
    names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM sources")}

    by_id = {r["id"]: r for r in rows}
    groups = cluster([Item(r["id"], r["title"], r["source_id"]) for r in rows])

    candidates: list[tuple[Story, Any]] = []
    for ids in groups:
        members = [by_id[i] for i in ids]
        if any(m["used_in_edition"] for m in members):
            continue  # already printed (or a follow-up to something already printed)
        stamps = [_parse_iso(m["published_at"]) or _parse_iso(m["fetched_at"]) for m in members]
        if not any(t and now - t <= lookback for t in stamps):
            continue
        non_research = [m for m in members if m["source_kind"] != "research"]
        pool = non_research or members
        lead = max(pool, key=lambda m: (m["reliability"], len(m["summary"] or ""), -m["id"]))
        src_ids = {m["source_id"] for m in members}
        for m in members:
            src_ids |= seen.get(m["id"], set())
        kind = "research" if not non_research else lead["source_kind"]
        published = _parse_iso(lead["published_at"]) or _parse_iso(lead["fetched_at"])
        summary = extractive_summary(lead["summary"] or "", int(ed["summary_chars"]))
        sc = score_story(title=lead["title"], summary=summary, reliability=lead["reliability"],
                         published=published, n_sources=len(src_ids), now=now)
        story = Story(
            title=lead["title"], source=lead["source_name"], url=lead["url"], published=published,
            summary=summary, why=why_it_matters(kind, sc.positive_hits), kind=kind, score=sc.total,
            article_ids=[m["id"] for m in members],
            also_covered_by=sorted(names[s] for s in src_ids if names.get(s) and s != lead["source_id"]),
            author=lead["author"] or "",
        )
        candidates.append((story, sc))

    min_score = float(ed["headlines_min_score"])
    news = [(s, sc) for s, sc in candidates if s.kind != "research"]
    heads = sorted([(s, sc) for s, sc in news if eligible_for_headlines(sc, min_score)],
                   key=lambda t: -t[0].score)[: int(ed["headlines_max"])]
    head_ids = {id(s) for s, _ in heads}
    research = sorted([(s, sc) for s, sc in candidates if s.kind == "research" and not sc.strong_negative],
                      key=lambda t: -t[0].score)[: int(ed["research_max"])]
    also = sorted([(s, sc) for s, sc in news if id(s) not in head_ids and sc.positive_hits
                   and not sc.strong_negative and sc.total >= min_score - 1.5],
                  key=lambda t: -t[0].score)[: int(ed["also_max"])]
    return Selection([s for s, _ in heads], [s for s, _ in research], [s for s, _ in also])


TITLE_CHARS = 150        # a freak 40-word headline must never stop the paper from fitting its pages
ALSO_TITLE_CHARS = 110


def _restrict(stories: list[Story], n: int, summary_chars: int, title_chars: int = TITLE_CHARS) -> list[Story]:
    out = []
    for s in stories[:n]:
        out.append(Story(**{**s.__dict__, "title": shorten(s.title, title_chars),
                            "summary": extractive_summary(s.summary, summary_chars) if s.summary else ""}))
    return out


def compose_edition(
    sel: Selection,
    learning: lib.Learning,
    cfg: dict[str, Any],
    day: date,
    issue_no: int | None,
    kind: str,
    limits: Limits,
) -> Edition:
    heads = _restrict(sel.headlines, limits.headlines, limits.summary_chars)
    research = _restrict(sel.research, limits.research, limits.summary_chars)
    also = _restrict(sel.also, limits.also, 0, ALSO_TITLE_CHARS)
    shown = heads + research + also

    texts = [f"{s.title}. {s.summary}" for s in shown]
    matches = lib.match_concepts(texts, learning.concepts)
    concept = lib.pick_concept_of_day(matches, learning.concepts, day)
    seen_in = None
    if matches:
        for s in shown:
            if lib.match_concepts([f"{s.title}. {s.summary}"], [concept]):
                seen_in = s.title
                break
    study = lib.study_five(matches, learning.concepts, day)
    todo = lib.todo_ten(
        [(s.title, s.source) for s in heads],
        research[0].title if research else None,
        study, learning.habits, day,
    )
    puzzle = pz.make_puzzle([s.title for s in shown], learning.puzzle_words, seed=day.toordinal())
    quiz = lib.pick_quiz(learning.quiz, day)[0]
    used = sorted({i for s in shown for i in s.article_ids})
    pub = cfg["publication"]
    return Edition(
        day=day, kind=kind, issue_no=issue_no, publication=pub["name"], tagline=pub["tagline"],
        headlines=heads, research=research, also=also, concept=concept, concept_seen_in=seen_in,
        study=study, todo=todo, puzzle=puzzle, quiz=quiz, quiet=not heads, used_article_ids=used,
    )
