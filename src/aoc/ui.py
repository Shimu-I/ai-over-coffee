"""Small, friendly terminal helpers (colour only when attached to a terminal)."""

from __future__ import annotations

import os
import random
import sys

_USE_COLOR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def _c(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _USE_COLOR else text


def bold(t: str) -> str: return _c("1", t)
def dim(t: str) -> str: return _c("2", t)
def green(t: str) -> str: return _c("32", t)
def red(t: str) -> str: return _c("31", t)
def yellow(t: str) -> str: return _c("33", t)


def ok(msg: str) -> str: return f"{green('✔')} {msg}"
def bad(msg: str) -> str: return f"{red('✖')} {msg}"
def warn(msg: str) -> str: return f"{yellow('!')} {msg}"


COFFEE_LINES = [
    "Brewing your morning briefing...",
    "Grinding the news beans...",
    "Steaming the headlines...",
    "Pouring a fresh edition...",
    "Reading the world's AI news so you don't have to doomscroll...",
]

CHEERS = [
    "Fresh, hot and checked against the source.",
    "Drink it while it's warm.",
    "Your cup is ready.",
    "Brewed with zero paid APIs and plenty of curiosity.",
]


def coffee_line(rng: random.Random | None = None) -> str:
    return (rng or random).choice(COFFEE_LINES)


def cheer(rng: random.Random | None = None) -> str:
    return (rng or random).choice(CHEERS)


def banner(title: str) -> str:
    return f"\n{bold('☕  ' + title)}\n"
