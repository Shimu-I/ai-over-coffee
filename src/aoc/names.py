"""The file name of a paper: its number, its date and that day's main headline.

    No. 3, 1 January 2027, Some headline.pdf

Used by the build, the download and the health checker, so it needs nothing but Python itself."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime

LONGEST = 90                       # of the headline; the whole name stays well under every system's limit
PATTERN = "No. *.pdf"
_NEW = re.compile(r"No\. \d+, (\d{1,2} [A-Z][a-z]+ \d{4})(?:, .*)?\.pdf")
_OLD = re.compile(r"AI-Over-Coffee-(\d{4}-\d{2}-\d{2})\.pdf")
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def clean(title: str) -> str:
    """The headline without what Windows, Android or GitHub refuse in a file name, shortened at a word."""
    t = unicodedata.normalize("NFC", title)
    t = re.sub(r"\s*:\s+", " - ", t).replace("/", "-").replace('"', "'")
    t = "".join(c for c in t if c not in '\\:*?<>|' and unicodedata.category(c)[0] != "C" or c in "\n\t")
    t = " ".join(t.split())
    if len(t) > LONGEST or len(t.encode()) > 2 * LONGEST:
        short = t[:LONGEST].encode()[:2 * LONGEST].decode(errors="ignore")
        t = short.rsplit(" ", 1)[0] if " " in short else short
    return t.strip(" .,;-")


def paper_name(number: int | str, day: date, title: str) -> str:
    title = clean(title)
    return f"No. {number}, {day.day} {_MONTHS[day.month - 1]} {day.year}" + (f", {title}" if title else "") + ".pdf"


def day_of(name: str) -> str | None:
    """The day a paper's file belongs to, from its new or its old name (AI-Over-Coffee-2026-12-31.pdf)."""
    if m := _OLD.fullmatch(name):
        return m.group(1)
    if m := _NEW.fullmatch(name):
        try:
            d, month, y = m.group(1).split()
            return date(int(y), _MONTHS.index(month) + 1, int(d)).isoformat()
        except ValueError:
            return None
    return None


def rename(name: str, serial: str | None, title: str | None) -> str:
    """A paper made before names had a number and a headline gets them too, when they are known."""
    day, number = day_of(name), re.search(r"\d+", serial or "")
    if not _OLD.fullmatch(name) or not day or not number:
        return name
    return paper_name(number.group(), datetime.strptime(day, "%Y-%m-%d").date(), title or "")
