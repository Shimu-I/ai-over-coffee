"""Group articles that describe the same announcement."""

from __future__ import annotations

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
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if find(i) == find(j):
                continue
            if _similar(toks[i], toks[j], items[i].title, items[j].title):
                parent[find(j)] = find(i)

    groups: dict[int, list[int]] = {}
    for idx, it in enumerate(items):
        groups.setdefault(find(idx), []).append(it.id)
    return list(groups.values())
