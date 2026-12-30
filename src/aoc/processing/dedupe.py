"""Group articles that describe the same announcement."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Sequence

from .text import tokens

JACCARD_MIN = 0.60
RATIO_MIN = 0.88
MIN_TOKENS = 3


@dataclass
class Item:
    id: int
    title: str
    source_id: str


def _similar(ta: set[str], tb: set[str], a: str, b: str) -> bool:
    if len(ta) < MIN_TOKENS or len(tb) < MIN_TOKENS:
        return a.lower().strip() == b.lower().strip()
    inter = len(ta & tb)
    union = len(ta | tb)
    jac = inter / union if union else 0.0
    if jac >= JACCARD_MIN:
        return True
    if jac >= 0.35:
        return SequenceMatcher(None, a.lower(), b.lower()).ratio() >= RATIO_MIN
    return False


def cluster(items: Sequence[Item]) -> list[list[int]]:
    """Return lists of item ids; each list is one story. Order of input is kept."""
    parent = list(range(len(items)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    toks = [tokens(it.title) for it in items]
    # Only titles that share a word can be similar, so compare those and skip the rest.
    having: dict[str, list[int]] = {}
    short: dict[str, int] = {}
    for j, it in enumerate(items):
        shared: Counter[int] = Counter()
        for t in toks[j]:
            shared.update(having.get(t, ()))
        near = sorted(i for i, n in shared.items() if n / (len(toks[i]) + len(toks[j]) - n) >= 0.35)
        same = short.setdefault(it.title.lower().strip(), j)
        for i in [same, *near] if same != j else near:
            if find(i) != find(j) and _similar(toks[i], toks[j], items[i].title, it.title):
                a, b = sorted((find(i), find(j)))
                parent[b] = a
        for t in toks[j]:
            having.setdefault(t, []).append(j)

    groups: dict[int, list[int]] = {}
    for idx, it in enumerate(items):
        groups.setdefault(find(idx), []).append(it.id)
    return list(groups.values())


SAME_EVENT = 0.17       # measured on a real day: true pairs reach down to about 0.16


def event_pairs(texts: Sequence[str], threshold: float = SAME_EVENT) -> list[tuple[int, int, float]]:
    """Pairs of texts that report the same event in different words: they share the day's rare words
    (names, products, amounts). Cosine similarity with rarer words counting more."""
    bags = [tokens(t) for t in texts]
    df = Counter(t for b in bags for t in b)
    weight = {t: math.log(1 + len(texts) / n) ** 2 for t, n in df.items()}
    norm = [math.sqrt(sum(weight[t] ** 2 for t in b)) or 1.0 for b in bags]
    out = []
    for i in range(len(bags)):
        for j in range(i + 1, len(bags)):
            sim = sum(weight[t] ** 2 for t in bags[i] & bags[j]) / (norm[i] * norm[j])
            if sim >= threshold:
                out.append((i, j, sim))
    return out
