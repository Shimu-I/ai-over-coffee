"""A small deterministic word search built from the day's own headlines."""

from __future__ import annotations

import random
import re
import unicodedata
from dataclasses import dataclass

from ..processing.text import STOPWORDS

# right, down, down-right, up-right, left, up
DIRECTIONS = [(0, 1), (1, 0), (1, 1), (-1, 1), (0, -1), (-1, 0)]
DIRECTION_NAMES = {(0, 1): "right", (1, 0): "down", (1, 1): "down-right",
                   (-1, 1): "up-right", (0, -1): "left", (-1, 0): "up"}
BLOCKLIST = {"KILL", "KILLED", "KILLING", "DEAD", "DEATH", "MURDER", "RAPE", "SEXUAL", "NAZI",
             "PORN", "SUICIDE", "SHOOT", "SHOOTING", "BOMB", "TERROR", "ABUSE", "HATE", "DRUGS"}


@dataclass
class Puzzle:
    size: int
    grid: list[list[str]]
    words: list[str]
    placements: dict[str, tuple[int, int, int, int]]  # word -> (row, col, drow, dcol)

    def key(self) -> list[str]:
        return [f"{w}: row {r + 1}, col {c + 1}, {DIRECTION_NAMES[(dr, dc)]}"
                for w, (r, c, dr, dc) in self.placements.items()]


def pick_words(titles: list[str], vocab: list[str], seed: int, n: int = 8, max_len: int = 10) -> list[str]:
    stop = {s.upper() for s in STOPWORDS}
    from_news: list[str] = []
    for title in titles:
        ascii_t = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
        for w in re.findall(r"[A-Za-z]{5,%d}" % max_len, ascii_t):
            up = w.upper()
            if up in stop or up in BLOCKLIST or up in from_news:
                continue
            from_news.append(up)
    rng = random.Random(seed)
    rng.shuffle(from_news)
    chosen = from_news[:4]
    pool = [w for w in vocab if w not in BLOCKLIST]
    rng.shuffle(pool)
    for w in pool:
        if len(chosen) >= n:
            break
        chosen.append(w)
    out: list[str] = []
    for w in sorted(set(chosen), key=lambda x: (-len(x), x)):
        if any(w in o or o in w for o in out):  # avoid words hiding inside other words
            continue
        out.append(w)
    return out[:n]


def build(words: list[str], seed: int, size: int = 12) -> Puzzle:
    words = sorted({w.upper() for w in words if 3 < len(w) <= size}, key=lambda x: (-len(x), x))
    best: Puzzle | None = None
    for attempt in range(25):
        rng = random.Random(seed * 1000 + attempt)
        cells: dict[tuple[int, int], str] = {}
        placements: dict[str, tuple[int, int, int, int]] = {}
        for w in words:
            for _ in range(300):
                dr, dc = rng.choice(DIRECTIONS)
                r, c = rng.randrange(size), rng.randrange(size)
                end_r, end_c = r + dr * (len(w) - 1), c + dc * (len(w) - 1)
                if not (0 <= end_r < size and 0 <= end_c < size):
                    continue
                coords = [(r + dr * i, c + dc * i) for i in range(len(w))]
                if all(cells.get(p, ch) == ch for p, ch in zip(coords, w)):
                    for p, ch in zip(coords, w):
                        cells[p] = ch
                    placements[w] = (r, c, dr, dc)
                    break
        grid = [[cells.get((r, c)) or rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for c in range(size)]
                for r in range(size)]
        puzzle = Puzzle(size, grid, [w for w in words if w in placements], placements)
        if best is None or len(puzzle.words) > len(best.words):
            best = puzzle
        if len(puzzle.words) == len(words):
            break
    assert best is not None
    return best


def make_puzzle(titles: list[str], vocab: list[str], seed: int, size: int = 12, n: int = 8) -> Puzzle:
    return build(pick_words(titles, vocab, seed, n=n, max_len=min(10, size)), seed, size)


def find_word(puzzle: Puzzle, word: str) -> bool:
    """Search the grid in all six directions (used by tests to prove solvability)."""
    g, n = puzzle.grid, puzzle.size
    for r in range(n):
        for c in range(n):
            for dr, dc in DIRECTIONS:
                if all(0 <= r + dr * i < n and 0 <= c + dc * i < n and g[r + dr * i][c + dc * i] == ch
                       for i, ch in enumerate(word)):
                    return True
    return False
