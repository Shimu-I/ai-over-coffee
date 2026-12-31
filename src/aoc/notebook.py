"""The reading notebook: a private web page where answers and marks are saved, and the reports made from them.

Off until site/config.json names the page and its storage and AOC_NOTES_KEY holds the private key.
The key is only ever put in the email link. It never goes in the PDF, because the PDFs of a public
repository can be downloaded by others."""

from __future__ import annotations

import calendar
import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from .db import utc_now_iso
from .editorial.compose import TOPIC_NAMES, Edition
from .processing.text import extractive_summary

TIMEOUT = 20


class NotebookError(Exception):
    pass


@dataclass
class Notebook:
    page: str = ""
    api: str = ""
    api_key: str = ""         # Supabase's publishable key: public by design, it opens nothing by itself
    key: str = ""             # the private key

    @classmethod
    def load(cls, root: Path) -> Notebook:
        try:
            c = json.loads((root / "site" / "config.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            c = {}
        return cls(c.get("page", ""), c.get("api", "").rstrip("/"), c.get("key", ""), os.environ.get("AOC_NOTES_KEY", "").strip())

    @property
    def ready(self) -> bool:
        return bool(self.page and self.api and self.api_key and self.key)

    def link(self, day: str, private: bool = False) -> str:
        if not self.page or (private and not self.key):
            return ""
        return f"{self.page}#{day}" + (f".{self.key}" if private else "")

    def call(self, name: str, **args: Any) -> Any:
        req = urllib.request.Request(
            f"{self.api}/rest/v1/rpc/{name}", data=json.dumps({"k": self.key, **args}).encode(),
            headers={"Content-Type": "application/json", "apikey": self.api_key})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                body = resp.read()
        except urllib.error.HTTPError as exc:
            raise NotebookError(f"HTTP {exc.code}") from exc      # never the request: it holds the key
        except OSError as exc:
            raise NotebookError(type(exc).__name__) from exc
        return json.loads(body) if body else None


def _id(kind: str, text: str) -> str:
    """Stable, so marks survive when the same edition is built again."""
    return f"{kind}_{hashlib.sha1(text.encode()).hexdigest()[:12]}"


MAKERS = {"OpenAI", "Anthropic", "Google DeepMind", "Google AI", "Meta", "Mistral AI", "xAI (SpaceXSI)", "DeepSeek"}
NEW_MODEL = re.compile(r"\b(gpt|claude|gemini|gemma|llama|muse|grok|mistral|deepseek|sora|genie)\b[\w\s,‑-]{0,24}?\d", re.I)
NOT_A_RELEASE = re.compile(r"system card|\bhow\b|\bhelps?\b|\bwith (gpt|claude|gemini)|customers?|safely|safety|bounty", re.I)


def is_moment(s: Any) -> bool:
    """Big enough for the page's year-by-year list: a lab's own new model, or news that four newsrooms told."""
    release = s.source in MAKERS and NEW_MODEL.search(s.title) and not NOT_A_RELEASE.search(s.title)
    return bool(release) or len(s.also_covered_by) >= 3


def edition_items(ed: Edition) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for where, stories in (("front", ed.headlines), ("more", ed.also), ("research", ed.research)):
        out += [{"id": _id("s", s.url), "kind": "story", "where": where, "title": s.title, "url": s.url,
                 "source": s.source, "summary": extractive_summary(s.summary, 300) if s.summary else "",
                 "topic": TOPIC_NAMES.get(s.topic, "") if s.kind == "research" or s.topic != "ml" else "AI news"}
                | ({"moment": True} if where != "research" and is_moment(s) else {}) for s in stories]
    out += [{"id": _id("q", q.text + q.about), "kind": "question", "title": q.text, "about": q.about} for q in ed.questions]
    out += [{"id": _id("t", t), "kind": "todo", "title": t} for t in ed.todo]
    if ed.serial:
        out.append({"id": "serial", "kind": "serial", "title": ed.serial})
    return out


# ---- reports ---------------------------------------------------------------------------

@dataclass
class Report:
    name: str                    # "week" | "month"
    first: date
    last: date
    editions: int = 0
    active_days: int = 0
    stories: int = 0
    front: int = 0
    front_read: int = 0
    read: list[dict[str, Any]] = field(default_factory=list)
    postponed: list[dict[str, Any]] = field(default_factory=list)
    missed_front: list[dict[str, Any]] = field(default_factory=list)
    topics: list[tuple[str, int, int]] = field(default_factory=list)      # name, read, printed
    answers: list[tuple[str, str]] = field(default_factory=list)
    questions: int = 0
    todos: int = 0
    todos_done: int = 0

    @property
    def unread(self) -> int:
        return self.stories - len(self.read) - len(self.postponed)

    @property
    def verdict(self) -> tuple[str, str]:
        """Plain rules: mostly the front page, since those are the stories the paper judged most important."""
        if not self.active_days:
            return "No reading marked", ("Nothing was marked or answered, so there is no way to tell whether you kept up. "
                                         "Open a story from the page and it counts as read.")
        front = self.front_read / self.front if self.front else 0
        days = self.active_days / self.editions if self.editions else 0
        facts = (f"You read {self.front_read} of {self.front} front-page stories and were active on "
                 f"{self.active_days} of {self.editions} days.")
        if front >= 0.6 and days >= 0.6:
            return "You are keeping up", facts
        if front >= 0.3 or days >= 0.5:
            return "You are partly keeping up", facts + " Reading the front page first is the quickest way to close the gap."
        return "You are falling behind", facts + " Even the lead story each morning would make a difference."

    @property
    def span(self) -> str:
        if self.name == "month":
            return f"{calendar.month_name[self.first.month]} {self.first.year}"
        return f"{self.first.day} {calendar.month_abbr[self.first.month]} to {self.last.day} {calendar.month_abbr[self.last.month]} {self.last.year}"


def make_report(name: str, first: date, last: date, data: dict[str, Any]) -> Report:
    r = Report(name, first, last)
    marks = {(m["day"], m["item"]): m for m in data.get("marks") or []}
    printed: Counter[str] = Counter()
    read: Counter[str] = Counter()
    active = set()
    for ed in data.get("editions") or []:
        r.editions += 1
        for it in ed["items"]:
            m = marks.get((ed["day"], it["id"])) or {}
            if m.get("status") or m.get("note"):
                active.add(ed["day"])
            if it["kind"] == "story":
                topic = it.get("topic") or "AI news"
                r.stories += 1
                printed[topic] += 1
                front = it.get("where") == "front"
                r.front += front
                if m.get("status") == "read":
                    r.read.append(it)
                    read[topic] += 1
                    r.front_read += front
                elif m.get("status") == "postponed":
                    r.postponed.append(it)
                elif front:
                    r.missed_front.append(it)
            elif it["kind"] == "question":
                r.questions += 1
                if m.get("note"):
                    r.answers.append((it["title"], m["note"]))
            elif it["kind"] == "todo":
                r.todos += 1
                r.todos_done += m.get("status") == "done"
    r.active_days = len(active)
    r.topics = [(t, read[t], n) for t, n in printed.most_common()]
    return r


def backup_csv(data: dict[str, Any]) -> str:
    """Everything you marked and wrote, as a table that any spreadsheet opens. The only copy outside the notebook."""
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Day", "Kind", "Title", "Mark", "Your answer", "Link"])
    items = {(e["day"], i["id"]): i for e in data.get("editions") or [] for i in e["items"]}
    for m in sorted(data.get("marks") or [], key=lambda m: (m["day"], m["item"])):
        it = items.get((m["day"], m["item"])) or {}
        row = [m["day"], it.get("kind", ""), it.get("title", ""), m.get("status") or "", m.get("note") or "", it.get("url", "")]
        w.writerow(["'" + c if c[:1] in "=+-@" and c else c for c in row])      # never run as a formula
    return out.getvalue()


def due_reports(conn: sqlite3.Connection, today: date) -> list[tuple[str, str, date, date]]:
    """The last finished week (Monday to Sunday) and month, unless already reported.
    Not tied to Mondays, so a missed run only delays a report. Skipped once it is a week old."""
    monday = today - timedelta(days=today.weekday())
    month_end = today.replace(day=1) - timedelta(days=1)
    week = monday - timedelta(days=7)
    out = []
    for name, key, first, last in (
        ("week", f"week-{week.isoformat()}", week, monday - timedelta(days=1)),
        ("month", f"month-{month_end:%Y-%m}", month_end.replace(day=1), month_end),
    ):
        sent = conn.execute("SELECT 1 FROM reports WHERE period = ?", (key,)).fetchone()
        if not sent and (today - last).days <= 7:
            out.append((name, key, first, last))
    return out


def mark_reported(conn: sqlite3.Connection, key: str) -> None:
    with conn:
        conn.execute("INSERT OR IGNORE INTO reports(period, sent_at) VALUES (?, ?)", (key, utc_now_iso()))


def valid_key(key: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_-]{32,64}", key))
