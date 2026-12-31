"""Build one edition: choose stories, lay out the PDF, check it, record it."""

from __future__ import annotations

import json
import os
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timezone, tzinfo
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from reportlab.lib.pagesizes import A4

from ..config import output_dir
from ..db import utc_now_iso
from ..learning import library as lib
from ..notebook import Notebook, edition_items
from ..names import day_of, paper_name
from ..pdf.covers import cover_for, load_covers
from ..pdf.fonts import get_fonts
from ..pdf.render import PAGES, build_pdf
from . import fixtures
from .compose import LIMIT_STEPS, Edition, compose_edition, select_stories
from .older import older_items


class BuildError(Exception):
    pass


@dataclass
class BuildResult:
    key: str
    kind: str
    path: Path
    pages: int
    story_count: int
    seconds: float
    reused: bool = False
    headlines: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def get_tz(cfg: dict[str, Any]) -> tzinfo:
    try:
        return ZoneInfo(cfg["schedule"]["timezone"])
    except Exception:  # noqa: BLE001 - bad name or missing tz database
        return timezone.utc


def validate_pdf(path: Path, pages: int = PAGES, publication: str = "") -> list[str]:
    """Re-open the finished file and check it is what we think it is."""
    problems: list[str] = []
    if not path.is_file() or path.stat().st_size < 2000:
        return ["PDF file is missing or too small"]
    if path.stat().st_size > 5_000_000:
        problems.append("PDF is unexpectedly large (over 5 MB)")
    try:
        from pypdf import PdfReader
    except ImportError:
        return problems
    reader = PdfReader(str(path))
    if len(reader.pages) != pages:
        problems.append(f"expected {pages} pages, found {len(reader.pages)}")
    for i, page in enumerate(reader.pages, 1):
        if abs(float(page.mediabox.width) - A4[0]) > 0.5 or abs(float(page.mediabox.height) - A4[1]) > 0.5:
            problems.append(f"page {i} is not A4")
        if len((page.extract_text() or "").strip()) < 40:
            problems.append(f"page {i} has almost no readable text")
    if reader.pages and publication and publication.lower() not in (reader.pages[0].extract_text() or "").lower():
        problems.append("masthead text not found on page 1")
    return problems


def _previous_cover(conn: sqlite3.Connection, day: date) -> str:
    row = conn.execute("SELECT digest FROM editions WHERE kind = 'real' AND edition_date < ? ORDER BY edition_date DESC LIMIT 1",
                       (day.isoformat(),)).fetchone()
    return json.loads(row["digest"] or "{}").get("cover", "") if row else ""


def _subject_line(ed: Edition, learning: lib.Learning) -> str:
    if not ed.headlines:
        return f"A quiet day in AI. Could you explain {ed.concept.name} to a friend?"
    lead = ed.headlines[0]
    return lib.subject_line(lead.title, lead.theme, learning.subjects, ed.day)


def digest(ed: Edition) -> dict[str, Any]:
    """The part of an edition the email and the reading notebook need."""
    return {
        "date": ed.day.strftime("%A, %d %B %Y"), "issue": ed.issue_no, "serial": ed.serial,
        "headlines": [{"title": s.title, "source": s.source, "url": s.url, "summary": s.summary} for s in ed.headlines],
        "concept": {"name": ed.concept.name, "what": ed.concept.what},
        "question": {"text": ed.questions[0].text, "about": ed.questions[0].about} if ed.questions else None,
        "items": edition_items(ed),
        "counts": {"also": len(ed.also), "research": len(ed.research), "questions": len(ed.questions)},
    }


def _release_articles(conn: sqlite3.Connection, key: str) -> None:
    conn.execute("UPDATE articles SET used_in_edition = NULL WHERE used_in_edition = ?", (key,))


def build_edition(
    conn: sqlite3.Connection,
    cfg: dict[str, Any],
    root: Path,
    *,
    kind: str = "real",
    now: datetime | None = None,
    rebuild: bool = False,
    learning: lib.Learning | None = None,
) -> BuildResult:
    if kind not in ("real", "preview", "sample"):
        raise ValueError(kind)
    t0 = time.monotonic()
    now = now or datetime.now(timezone.utc)
    tz = get_tz(cfg)
    released = False
    day = now.astimezone(tz).date()
    stamp = now.astimezone(tz).strftime("%Y%m%d-%H%M%S")
    out_dir = output_dir(cfg, root)
    out_dir.mkdir(parents=True, exist_ok=True)

    if kind == "real":
        key = day.isoformat()
        out_path = out_dir / f"AI-Over-Coffee-{key}.pdf"      # its final name needs the headline, so it comes later
        existing = conn.execute("SELECT * FROM editions WHERE edition_date = ?", (key,)).fetchone()
        if existing and existing["pdf_path"] and Path(existing["pdf_path"]).is_file() and not rebuild:
            return BuildResult(key, kind, Path(existing["pdf_path"]), existing["page_count"] or 0,
                               existing["story_count"] or 0, time.monotonic() - t0, reused=True,
                               notes=[f"Today's edition already exists (status: {existing['status']}); reusing it."])
        if existing and existing["status"] == "sent" and rebuild:
            raise BuildError("Today's edition was already emailed. Rebuilding would change what you received; "
                             "wait for tomorrow, or build a preview instead.")
        issue_no = conn.execute("SELECT COUNT(*) FROM editions WHERE kind='real' AND edition_date <> ?", (key,)).fetchone()[0] + 1
        if existing:
            # Rebuilding: free this edition's stories so they can be chosen again. Nothing is committed
            # until the new PDF is finished and checked; any failure rolls this back.
            _release_articles(conn, key)
            released = True
    else:
        key = f"{kind}-{stamp}"
        out_path = out_dir / f"{kind.upper()}-AI-Over-Coffee-{stamp}.pdf"
        issue_no = None

    try:
        sel = fixtures.sample_selection(now) if kind == "sample" else select_stories(conn, cfg, now)
        learning = learning or lib.load_learning(root)
        fonts = get_fonts(root)
        cover = cover_for(day, load_covers(root), _previous_cover(conn, day))
        notebook_url = Notebook.load(root).link(key) if kind == "real" else ""

        tmp = out_path.with_suffix(".building.pdf")
        edition: Edition | None = None
        pages = 0
        notes: list[str] = []
        for step, limits in enumerate(LIMIT_STEPS):
            candidate = compose_edition(sel, learning, cfg, day, issue_no, kind, limits)
            try:
                pages = build_pdf(candidate, tmp, fonts, tz, notebook_url, cover)
            except Exception as exc:  # noqa: BLE001 - layout overflow: try again with less
                notes.append(f"layout attempt {step + 1} failed ({type(exc).__name__}); using fewer stories")
                continue
            if pages == PAGES:
                edition = candidate
                if step:
                    notes.append(f"trimmed to fit {PAGES} pages")
                break
            notes.append(f"layout attempt {step + 1} needed {pages} pages; using fewer stories")
        if edition is None:
            tmp.unlink(missing_ok=True)
            raise BuildError(f"Could not fit the edition on {PAGES} pages, even trimmed. Details: {'; '.join(notes)}")

        problems = validate_pdf(tmp, PAGES, edition.publication)
        if problems:
            tmp.unlink(missing_ok=True)
            raise BuildError("The finished PDF failed its checks: " + "; ".join(problems))
        if kind == "real":
            out_path = out_dir / paper_name(issue_no, day, edition.headlines[0].title if edition.headlines else "A quiet day in AI")
            for old in out_dir.glob("*.pdf"):          # a rebuild can have another headline: one file for each day
                if day_of(old.name) == key and old != out_path:
                    old.unlink()
        os.replace(tmp, out_path)

        info = digest(edition)
        if kind == "real":
            info["items"] += older_items(conn, cfg, root, edition, now)
        story_count = len(edition.headlines) + len(edition.research) + len(edition.also)
        with conn:
            if kind == "real":
                _release_articles(conn, key)
            conn.execute(
                """INSERT INTO editions(edition_date, pdf_path, status, page_count, built_at, attempts, kind, story_count, digest)
                   VALUES (?,?,?,?,?,0,?,?,?)
                   -- a rebuild updates the row in place: the delivery log refers to it
                   ON CONFLICT(edition_date) DO UPDATE SET pdf_path=excluded.pdf_path, status=excluded.status,
                       page_count=excluded.page_count, built_at=excluded.built_at, attempts=0, kind=excluded.kind,
                       story_count=excluded.story_count, digest=excluded.digest, sent_at=NULL, last_error=NULL""",
                (key, str(out_path), "built", pages, utc_now_iso(), kind, story_count, json.dumps({**info, "cover": cover.name if cover else "",
                                                      "subject": _subject_line(edition, learning)})),
            )
            if kind == "real" and edition.used_article_ids:
                conn.executemany("UPDATE articles SET used_in_edition = ? WHERE id = ?",
                                 [(key, i) for i in edition.used_article_ids])
    except BaseException:
        if released:
            conn.rollback()
        raise
    return BuildResult(key, kind, out_path, pages, story_count, time.monotonic() - t0,
                       headlines=[s.title for s in edition.headlines], notes=notes)
