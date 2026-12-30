"""Learning content: concepts, study list, to-do list, brainstorming questions."""

from __future__ import annotations

import random
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from ..config import project_root
from ..processing.text import shorten


@dataclass
class Resource:
    title: str
    url: str
    kind: str = "link"


@dataclass
class Concept:
    id: str
    name: str
    what: str
    interesting: str
    task: str
    keywords: list[str]
    resources: list[Resource]
    foundation: bool = False


BRAINSTORM_THEMES = ("open", "policy", "business", "compute", "research", "model", "company", "industry",
                     "concept", "connect", "general")


@dataclass
class Question:
    text: str
    about: str = ""       # the story, paper or concept it is about
    where: str = ""       # where in the paper to find it, e.g. "page 1"


@dataclass
class Learning:
    concepts: list[Concept]
    habits: list[str]
    brainstorm: dict[str, list[str]]
    subjects: dict[str, list[str]]        # the questions that end the email's subject line


def load_learning(root: Path | None = None) -> Learning:
    root = root or project_root()
    path = root / "config" / "learning.yaml"
    with open(path, encoding="utf-8") as fh:
        data: dict[str, Any] = yaml.safe_load(fh) or {}
    concepts = []
    for c in data.get("concepts", []):
        concepts.append(Concept(
            id=c["id"], name=c["name"], what=c["what"], interesting=c["interesting"], task=c["task"],
            keywords=[k.lower() for k in c.get("keywords", [])],
            resources=[Resource(r["title"], r["url"], r.get("kind", "link")) for r in c.get("resources", [])],
            foundation=bool(c.get("foundation", False)),
        ))
    learning = Learning(concepts, list(data.get("habits", [])),
                        {k: list(v or []) for k, v in (data.get("brainstorm") or {}).items()},
                        {k: list(v or []) for k, v in (data.get("subjects") or {}).items()})
    validate(learning)
    return learning


def validate(learning: Learning) -> None:
    ids = [c.id for c in learning.concepts]
    if len(ids) != len(set(ids)):
        raise ValueError("learning.yaml: duplicate concept ids")
    if len(learning.concepts) < 6:
        raise ValueError("learning.yaml: need at least 6 concepts")
    for c in learning.concepts:
        if not c.resources:
            raise ValueError(f"learning.yaml: concept {c.id} has no resources")
        for r in c.resources:
            if not r.url.startswith("https://"):
                raise ValueError(f"learning.yaml: {c.id}: resource URL must be https: {r.url}")
    if not learning.habits:
        raise ValueError("learning.yaml: habits must not be empty")
    for theme in BRAINSTORM_THEMES:
        if not learning.brainstorm.get(theme):
            raise ValueError(f"learning.yaml: brainstorm needs at least one question under '{theme}'")
    for q in (q for group in (learning.brainstorm, learning.subjects) for qs in group.values() for q in qs):
        if not isinstance(q, str) or not q.strip().endswith("?"):
            raise ValueError(f"learning.yaml: brainstorm and subjects entries must be questions ending in '?': {q!r}")


SUBJECT_CHARS = 88
_SECURITY = re.compile(r"\b(?:hack\w*|breach\w*|stolen|theft|leak\w*|cyber\w*|spyware|scam\w*)\b", re.I)
_BREAKS = [re.compile(r" [—–-] |[:;] |, (?=says\b|say\b|warns?\b|report\b)", re.I), re.compile(r", | but | while | after | because ")]
_OPENING = re.compile(r"(?:after|from|as|while|with|when|if|in|for|despite|amid|before)\b", re.I)    # "After X, Y": X alone says nothing


def short_headline(title: str, limit: int = SUBJECT_CHARS) -> str:
    """The headline, or its first complete part when it is too long for a subject line."""
    title = " ".join(title.split()).rstrip(" .")
    if len(title) <= limit:
        return title
    for pattern in _BREAKS if not _OPENING.match(title) else []:
        for at in reversed([m.start() for m in pattern.finditer(title) if 24 <= m.start() <= limit]):
            head = title[:at]
            if head.count('"') % 2 == 0 and head.count("(") == head.count(")"):
                return head
    return shorten(title, limit)


def subject_line(title: str, theme: str, subjects: dict[str, list[str]], day: date) -> str:
    """The lead story, then a short question about it. Rules only, so it never claims more than the headline does."""
    head = short_headline(title)
    asks = subjects.get("security" if _SECURITY.search(title) else theme) or subjects.get("industry") or []
    if head.endswith("?") or not asks:
        return head
    ask = asks[day.toordinal() % len(asks)]
    return f"{head}{'' if head.endswith(('…', '!')) else '.'} {ask}"


def _count(text: str, keyword: str) -> int:
    pat = r"(?<![a-z0-9])" + re.escape(keyword) + r"(?![a-z0-9])"
    return min(3, len(re.findall(pat, text)))


def match_concepts(texts: list[str], concepts: list[Concept]) -> list[tuple[Concept, int]]:
    blob = " ".join(texts).lower()
    scored = []
    for order, c in enumerate(concepts):
        hits = sum(_count(blob, k) for k in c.keywords)
        if hits:
            scored.append((hits, -order, c))
    scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
    return [(c, h) for h, _, c in scored]


def _rotation(concepts: list[Concept], day: date) -> list[Concept]:
    pool = [c for c in concepts if c.foundation] or list(concepts)
    off = day.toordinal() % len(pool)
    return pool[off:] + pool[:off]


def pick_concept_of_day(matches: list[tuple[Concept, int]], concepts: list[Concept], day: date) -> Concept:
    return matches[0][0] if matches else _rotation(concepts, day)[0]


def study_five(matches: list[tuple[Concept, int]], concepts: list[Concept], day: date, n: int = 5) -> list[Concept]:
    chosen: list[Concept] = []
    for c, _ in matches:
        if c not in chosen:
            chosen.append(c)
        if len(chosen) == n:
            return chosen
    for c in _rotation(concepts, day) + concepts:
        if c not in chosen:
            chosen.append(c)
        if len(chosen) == n:
            break
    return chosen


def todo_ten(
    headline_titles_sources: list[tuple[str, str]],
    research_title: str | None,
    study: list[Concept],
    habits: list[str],
    day: date,
    n: int = 10,
) -> list[str]:
    items: list[str] = []

    def add(text: str) -> None:
        if text not in items:
            items.append(text)

    for title, source in headline_titles_sources[:3]:
        add(f"Read the original: {shorten(title, 58)} ({source}), page 1.")
    if research_title:
        add(f"Skim the abstract and figures of: {shorten(research_title, 62)}.")
    if study:
        add(f"Spend 20 minutes on study item 1: {study[0].name}.")
    add("Pick one brainstorming question on this page and write three lines.")
    rng = random.Random(day.toordinal())
    pool = [h for h in habits if h not in items]
    rng.shuffle(pool)
    for h in pool:
        if len(items) >= n:
            break
        add(h)
    return items[:n]


def brainstorm(
    headlines: list[tuple[str, str]],
    papers: list[tuple[str, str]],
    concept: Concept,
    questions: dict[str, list[str]],
    day: date,
    n: int = 6,
) -> list[Question]:
    """Open questions about what today's paper actually printed. `headlines` and `papers` are
    (title, theme) pairs. The same day always gives the same questions; none repeats in an edition."""
    rng = random.Random(day.toordinal() * 11 + 5)
    pools = {k: rng.sample(v, len(v)) for k, v in sorted(questions.items())}
    used: set[str] = set()
    out: list[Question] = []

    def ask(theme: str, about: str = "", where: str = "") -> None:
        for q in pools.get(theme, []) + pools.get("general", []):
            if q not in used:
                used.add(q)
                out.append(Question(q, about, where))
                return

    for title, theme in headlines[:3]:
        ask(theme, title, "page 1")
    for title, _ in papers[:1]:
        ask("research", title, "page 4")
    ask("concept", concept.name, "page 3")
    if len(headlines) >= 2:
        ask("connect", f"{shorten(headlines[0][0], 60)} + {shorten(headlines[1][0], 60)}", "page 1")
    while len(out) < n:
        before = len(out)
        ask("general")
        if len(out) == before:
            break
    return out[:n]
