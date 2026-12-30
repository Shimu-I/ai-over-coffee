"""Learning content: concepts, study list, to-do list, quiz."""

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


@dataclass
class Learning:
    concepts: list[Concept]
    quiz: list[dict[str, str]]
    habits: list[str]
    puzzle_words: list[str]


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
    learning = Learning(concepts, list(data.get("quiz", [])), list(data.get("habits", [])),
                        [w.upper() for w in data.get("puzzle_words", [])])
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
    if not learning.quiz or not learning.habits:
        raise ValueError("learning.yaml: quiz and habits must not be empty")
    for q in learning.quiz:
        if not q.get("q") or not q.get("a"):
            raise ValueError("learning.yaml: every quiz item needs q and a")
    for w in learning.puzzle_words:
        if not re.fullmatch(r"[A-Z]{4,10}", w):
            raise ValueError(f"learning.yaml: puzzle word must be 4-10 letters A-Z: {w}")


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
        add(f"Read the original: {shorten(title, 58)} ({source}). Scan its QR code on page 1.")
    if research_title:
        add(f"Skim the abstract and figures of: {shorten(research_title, 62)}.")
    if study:
        add(f"Spend 20 minutes on study item 1: {study[0].name}.")
    add("Solve the word search before your coffee cools.")
    add("Answer the quick quiz without peeking.")
    rng = random.Random(day.toordinal())
    pool = [h for h in habits if h not in items]
    rng.shuffle(pool)
    for h in pool:
        if len(items) >= n:
            break
        add(h)
    return items[:n]


def pick_quiz(quiz: list[dict[str, str]], day: date, n: int = 1) -> list[dict[str, str]]:
    rng = random.Random(day.toordinal() * 7 + 3)
    idx = list(range(len(quiz)))
    rng.shuffle(idx)
    return [quiz[i] for i in idx[:n]]
