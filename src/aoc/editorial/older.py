"""Older news still worth reading, for the interactive page only: the PDF and the email stay with fresh news.

Each day a few strong stories from recent weeks that never made the paper, and one landmark from
config/landmarks.yaml. Age counts for nothing here; the source, the coverage and the subject do."""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import yaml

from ..notebook import Notebook, NotebookError
from ..processing.dedupe import Item, cluster
from ..processing.text import extractive_summary, usable_summary
from ..ranking.score import score_story
from .compose import TOPIC_NAMES, Edition, Story, _parse_iso, merge_events, pick_varied, topic_of

log = logging.getLogger("aoc.older")
STORIES, OLDEST_DAYS, MIN_SCORE = 4, 45, 4.0
FIRST_LANDMARK = date(2026, 12, 31)


def _item(title: str, url: str, source: str, summary: str, topic: str, when: str) -> dict[str, Any]:
    return {"id": "o_" + hashlib.sha1(url.encode()).hexdigest()[:12], "kind": "older", "title": title, "url": url,
            "source": source, "summary": summary, "topic": topic, "when": when}


def landmark(root: Path, day: date) -> list[dict[str, Any]]:
    try:
        found = yaml.safe_load((root / "config" / "landmarks.yaml").read_text(encoding="utf-8"))["landmarks"]
        m = found[(day - FIRST_LANDMARK).days % len(found)]
        return [_item(m["title"], m["url"], m["by"], m["why"], "Landmark", str(m["year"]))]
    except (OSError, yaml.YAMLError, KeyError, TypeError, ZeroDivisionError) as exc:
        log.warning("no landmark today: %s", type(exc).__name__)
        return []


def _in_notebook(root: Path, day: date) -> set[str]:
    """What the notebook has shown lately: it remembers even when the history on GitHub was lost."""
    nb = Notebook.load(root)
    if not nb.ready:
        return set()
    try:
        found = nb.call("nb_range", d1=(day - timedelta(days=OLDEST_DAYS)).isoformat(), d2=(day - timedelta(days=1)).isoformat())
        return {i["url"] for e in found["editions"] for i in e["items"] if i.get("url")}
    except (NotebookError, KeyError, TypeError) as exc:
        log.warning("older stories chosen without the notebook (%s)", exc)
        return set()


def recent_weeks(conn: sqlite3.Connection, cfg: dict[str, Any], root: Path, edition: Edition, now: datetime) -> list[dict[str, Any]]:
    fresh = timedelta(hours=int(cfg["edition"]["lookback_hours"]))
    rows = conn.execute(
        """SELECT a.id, a.title, a.url, a.summary, a.published_at, a.used_in_edition, a.source_id, s.name AS source_name,
                  s.kind AS source_kind, s.reliability AS reliability
           FROM articles a JOIN sources s ON s.id = a.source_id
           WHERE a.published_at >= ? AND s.kind <> 'research'""", ((now - timedelta(days=OLDEST_DAYS)).isoformat(),)).fetchall()
    shown = {i["url"] for r in conn.execute("SELECT digest FROM editions WHERE kind = 'real' AND edition_date < ? AND digest IS NOT NULL",
                                            (edition.day.isoformat(),))
             for i in json.loads(r["digest"] or "{}").get("items") or [] if i.get("url")}
    shown |= _in_notebook(root, edition.day)
    by_id = {r["id"]: r for r in rows}
    cands = []
    for ids in cluster([Item(r["id"], r["title"], r["source_id"]) for r in rows]):
        members = [by_id[i] for i in ids]
        times = [t for m in members if (t := _parse_iso(m["published_at"]))]
        if not times or any(m["used_in_edition"] or m["url"] in shown for m in members) or now - max(times) <= fresh:
            continue                                  # printed or shown before, or still fresh enough for the paper
        lead = max(members, key=lambda m: (m["reliability"], len(m["summary"] or ""), -m["id"]))
        text = usable_summary(lead["title"], lead["summary"] or "")
        published = _parse_iso(lead["published_at"])
        sources = {m["source_name"] for m in members}
        sc = score_story(title=lead["title"], summary=text, reliability=lead["reliability"], published=published,
                         n_sources=len(sources), now=now)
        lasting = sc.total - sc.parts["recency"]
        if not text or not sc.positive_hits or sc.negative_hits or lasting < MIN_SCORE:
            continue
        cands.append((Story(title=lead["title"], source=lead["source_name"], url=lead["url"], published=published,
                            summary=extractive_summary(text, 300), why="", kind=lead["source_kind"], score=lasting,
                            also_covered_by=sorted(sources - {lead["source_name"]}), topic=topic_of(lead["title"], text, {m["source_id"] for m in members})), sc))
    printed = [f"{r['title']} {usable_summary(r['title'], r['summary'] or '')[:300]}" for r in rows if r["used_in_edition"]]
    printed += [f"{s.title} {s.summary[:300]}" for s in (*edition.headlines, *edition.also)]
    best = sorted((s for s, _ in merge_events(cands, printed)), key=lambda s: -s.score)
    return [_item(s.title, s.url, s.source, s.summary, TOPIC_NAMES.get(s.topic, "") if s.topic != "ml" else "AI news",
                  f"{s.published.day} {s.published:%B}") for s in pick_varied(best, STORIES)]


def older_items(conn: sqlite3.Connection, cfg: dict[str, Any], root: Path, edition: Edition, now: datetime | None = None) -> list[dict[str, Any]]:
    """An extra for the page, so trouble here must never stop the paper."""
    now = now or datetime.now(timezone.utc)
    try:
        stories = recent_weeks(conn, cfg, root, edition, now)
    except Exception as exc:  # noqa: BLE001
        log.warning("no older stories today: %s: %s", type(exc).__name__, exc)
        stories = []
    return stories + landmark(root, edition.day)
