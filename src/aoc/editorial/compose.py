"""Choose the day's stories and assemble an Edition. No LLM: rules and templates only."""

from __future__ import annotations

import re
import sqlite3
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

from ..learning import library as lib
from ..processing.dedupe import Item, cluster, event_pairs
from ..processing.text import extractive_summary, shorten, usable_summary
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
    world: bool = False            # news from outside the US
    topic: str = ""                # vision | agents | robotics | llm | ml, see topic_of
    theme: str = "industry"        # which "why it matters" and brainstorming group it belongs to


@dataclass
class Selection:
    headlines: list[Story]
    research: list[Story]
    also: list[Story]
    scanned: int = 0                                              # fresh articles considered
    by_source: list[tuple[str, int]] = field(default_factory=list)   # and where they came from


@dataclass
class Limits:
    headlines: int
    research: int
    also: int
    summary_chars: int


LIMIT_STEPS = [Limits(5, 5, 8, 420), Limits(5, 4, 6, 340), Limits(4, 3, 4, 260), Limits(3, 2, 2, 200)]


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
    questions: list[lib.Question]
    quiet: bool
    used_article_ids: list[int]
    scanned: int = 0
    by_source: list[tuple[str, int]] = field(default_factory=list)

    @property
    def serial(self) -> str:
        """The paper's running number, to keep track of which one it is."""
        return f"No. {self.issue_no}" if self.issue_no else ""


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


def theme_of(kind: str, hits: list[str]) -> str:
    h = set(hits)
    if "open release" in h:
        return "open"
    if "policy/safety" in h:
        return "policy"
    if "business" in h:
        return "business"
    if "compute" in h:
        return "compute"
    if kind == "research" or "research" in h:
        return "research"
    if h & {"model/capability", "known model family", "announcement"}:
        return "model"
    return "company" if kind == "company" else "industry"


def why_it_matters(kind: str, hits: list[str]) -> str:
    return WHY[theme_of(kind, hits)]


def pick_varied(stories: list[Story], n: int, per_source: int = 2) -> list[Story]:
    """The best n, but no source gets more than `per_source` places while others are waiting."""
    count: Counter[str] = Counter()
    first: list[Story] = []
    waiting: list[Story] = []
    for s in sorted(stories, key=lambda s: -s.score):
        if count[s.source] < per_source:
            count[s.source] += 1
            first.append(s)
        else:
            waiting.append(s)
    return sorted((first + waiting)[:n], key=lambda s: -s.score)


# The first pattern that matches the headline decides; the abstract is asked only if none does.
TOPICS = [
    ("robotics", "Robotics", r"robot\w*|humanoids?|embodied|vlas?|vision-language-action|manipulation|autonomous (?:driving|vehicles?)|robotaxis?"),
    ("agents", "Agents", r"agents?|agentic|multi-agent|tool[- ]use|tool[- ]calling|computer use"),
    ("vision", "Computer vision", r"vision|visual\w*|images?|videos?|3d|segmentation|object detection|pixels?|gaussian splatting|"
                                  r"vlms?|multimodal|text-to-image|point clouds?|ocr|camera"),
    ("llm", "LLMs", r"llms?|language models?|gpt\S*|claude|gemini|chatgpt|transformers?|prompt\w*|tokens?|tokeni[sz]\w*|chatbots?"),
]
TOPIC_NAMES = {key: name for key, name, _ in TOPICS} | {"ml": "Machine learning"}
FEED_TOPIC = {"arxiv_cs_cv": "vision", "arxiv_cs_ma": "agents", "arxiv_cs_ro": "robotics", "arxiv_cs_cl": "llm"}
RESEARCH_TOPICS = ("vision", "llm", "agents", "ml")        # each gets a paper every day there is one

NVIDIA = re.compile(r"\bnvidia\b", re.I)
FRONTIER = re.compile(r"\b(?:openai|chatgpt|anthropic|claude|deepmind|gemini|meta ai|llama|xai|spacexsi|grok|mistral|deepseek|qwen|cohere)\b", re.I)
WORLD = re.compile(r"\b(?:chin(?:a|ese)|india\w*|japan\w*|korea\w*|taiwan\w*|singapore\w*|bangladesh\w*|africa\w*|nigeria\w*|"
                   r"europe\w*|eu|uk|brit(?:ain|ish)|french|france|german\w*|gulf|uae|saudi|brazil\w*|alibaba|tencent|baidu|bytedance|"
                   r"huawei|samsung|deepseek|qwen|moonshot|zhipu|mistral)\b", re.I)
WORLD_SOURCES = {"scmp", "pandaily", "technode", "aim", "koreatimes", "techcabal", "restofworld", "sifted"}


def topic_of(title: str, summary: str, source_ids: set[str]) -> str:
    for text in (title, summary[:300]):
        for key, _, pat in TOPICS:
            if re.search(rf"\b(?:{pat})\b", text, re.I):
                return key
    return next((FEED_TOPIC[s] for s in sorted(source_ids) if s in FEED_TOPIC), "ml")


def pick_research(stories: list[Story], n: int) -> list[Story]:
    """The best paper of each main topic first, then the best of the rest."""
    ranked = sorted(stories, key=lambda s: -s.score)
    chosen = [s for t in RESEARCH_TOPICS if (s := next((x for x in ranked if x.topic == t), None))][:n]
    return sorted(chosen + [s for s in ranked if s not in chosen][: n - len(chosen)], key=lambda s: -s.score)


EVENT_MIN_TEXTS = 25      # rare words can only be told from common ones when there is enough to read
FOLLOW_UP = 0.25          # this close to something already printed means it is the same news again


def merge_events(cands: list[tuple[Story, Any]], printed: list[str]) -> list[tuple[Story, Any]]:
    """Outlets word the same news differently. Keep the best telling of each event, credit the others,
    and lift it: news that several newsrooms picked up matters more."""
    if len(cands) < EVENT_MIN_TEXTS:
        return cands
    cands = sorted(cands, key=lambda c: -c[0].score)
    n = len(cands)
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            i = parent[i]
        return i
    repeats = set()
    for i, j, sim in event_pairs([f"{s.title} {s.summary[:300]}" for s, _ in cands] + printed):
        if i >= n:
            continue
        if j >= n:
            if sim >= FOLLOW_UP:
                repeats.add(i)
        elif cands[i][0].source != cands[j][0].source:
            a, b = sorted((find(i), find(j)))
            parent[b] = a
    out = []
    for i, (story, sc) in enumerate(cands):
        if find(i) != i:
            continue
        group = [k for k in range(n) if find(k) == i]
        if repeats & set(group):
            continue
        others = {cands[k][0].source for k in group} | {x for k in group for x in cands[k][0].also_covered_by}
        before = min(len(story.also_covered_by), 3)
        story.also_covered_by = sorted(others - {story.source})
        lift = min(len(story.also_covered_by), 3) - before
        story.score = round(story.score + lift, 3)
        sc.total, sc.parts["coverage"] = story.score, sc.parts["coverage"] + lift
        story.article_ids = [a for k in group for a in cands[k][0].article_ids]
        out.append((story, sc))
    return out


def reserve(chosen: list[Story], pool: list[Story], shown: list[Story], wanted: list[Callable[[Story], bool]]) -> list[Story]:
    """Make room for a wanted subject that is missing from the paper, if the day has a story on it.
    It takes the place of the weakest choice that no other wanted subject depends on."""
    chosen = list(chosen)
    for want in wanted:
        if any(want(s) for s in shown + chosen):
            continue
        extra = next((s for s in sorted(pool, key=lambda s: -s.score) if want(s) and s not in chosen), None)
        if not extra:
            continue
        spare = [s for s in chosen if not any(w(s) and sum(map(w, shown + chosen)) == 1 for w in wanted)]
        if spare:
            chosen.remove(min(spare, key=lambda s: s.score))
            chosen.append(extra)
    return sorted(chosen, key=lambda s: -s.score)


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
        text = usable_summary(lead["title"], lead["summary"] or "")
        summary = extractive_summary(text, int(ed["summary_chars"]))
        sc = score_story(title=lead["title"], summary=text, reliability=lead["reliability"],
                         published=published, n_sources=len(src_ids), now=now)
        story = Story(
            title=lead["title"], source=lead["source_name"], url=lead["url"], published=published,
            summary=summary, why=why_it_matters(kind, sc.positive_hits), kind=kind, score=sc.total,
            article_ids=[m["id"] for m in members],
            also_covered_by=sorted(names[s] for s in src_ids if names.get(s) and s != lead["source_id"]),
            author=lead["author"] or "", theme=theme_of(kind, sc.positive_hits),
            topic=topic_of(lead["title"], text, src_ids), world=bool(src_ids & WORLD_SOURCES or WORLD.search(lead["title"])),
        )
        candidates.append((story, sc))

    min_score = float(ed["headlines_min_score"])
    printed = [f"{r['title']} {usable_summary(r['title'], r['summary'] or '')[:300]}" for r in rows
               if r["used_in_edition"] and r["source_kind"] != "research"]
    news = merge_events([(s, sc) for s, sc in candidates if s.kind != "research" and not sc.strong_negative], printed)
    heads = pick_varied([s for s, sc in news if eligible_for_headlines(sc, min_score)], int(ed["headlines_max"]))
    head_ids = {id(s) for s in heads}
    research = pick_research([s for s, sc in candidates if s.kind == "research" and not sc.strong_negative],
                             int(ed["research_max"]))
    runners_up = [s for s, sc in news if id(s) not in head_ids and sc.positive_hits
                  and not sc.strong_negative and sc.total >= min_score - 1.5]
    if heads and len(heads) < int(ed["headlines_max"]):
        # There is a real lead, so the best runners-up join it. With no lead at all, page 1 stays quiet.
        extra = pick_varied(runners_up, int(ed["headlines_max"]) - len(heads))
        heads += extra
        runners_up = [s for s in runners_up if s not in extra]
    also = pick_varied(runners_up, int(ed["also_max"]))
    also = reserve(also, runners_up, heads, [
        lambda s: bool(NVIDIA.search(s.title)) or s.source.startswith("NVIDIA"),
        lambda s: bool(FRONTIER.search(f"{s.source} {s.title}")),
        lambda s: s.world,
        lambda s: s.topic == "vision",
        lambda s: s.topic == "agents",
    ])
    fresh = [r for r in rows if (t := _parse_iso(r["published_at"]) or _parse_iso(r["fetched_at"])) and now - t <= lookback]
    return Selection(heads, research, also, len(fresh), Counter(r["source_name"] for r in fresh).most_common())


TITLE_CHARS = 150        # a freak 40-word headline must never stop the paper from fitting its pages
ALSO_TITLE_CHARS = 130
ALSO_SUMMARY_CHARS = 240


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
    also = _restrict(sel.also, limits.also, min(limits.summary_chars, ALSO_SUMMARY_CHARS), ALSO_TITLE_CHARS)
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
    questions = lib.brainstorm([(s.title, s.theme) for s in heads], [(s.title, s.theme) for s in research],
                               concept, learning.brainstorm, day)
    used = sorted({i for s in shown for i in s.article_ids})
    pub = cfg["publication"]
    return Edition(
        day=day, kind=kind, issue_no=issue_no, publication=pub["name"], tagline=pub["tagline"],
        headlines=heads, research=research, also=also, concept=concept, concept_seen_in=seen_in,
        study=study, todo=todo, questions=questions, quiet=not heads, used_article_ids=used,
        scanned=sel.scanned, by_source=list(sel.by_source),
    )
