"""Send a built edition once, record the outcome, and never send the same edition twice."""

from __future__ import annotations

import json
import logging
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from ..config import project_root
from ..db import utc_now_iso
from ..notebook import Notebook
from ..pdf.covers import email_banner, load_covers
from ..pdf.fonts import serif_files
from .mailer import PHOTO_ID, MailSettings, build_message, connect, send_email
from .template import html_body

log = logging.getLogger("aoc.deliver")


@dataclass
class DeliverResult:
    key: str
    status: str   # sent | skipped | failed | blocked
    message: str
    permanent: bool = False   # True when retrying cannot help (needs a human)


def _subject(cfg: dict[str, Any], key: str, kind: str, line: str = "") -> str:
    prefix = cfg["email"]["subject_prefix"]
    if kind == "sample":
        return f"{prefix} - SAMPLE edition (test data)"
    if kind == "preview":
        return f"{prefix} - preview"
    return f"{prefix}: {line or key}"


def _banner(cfg: dict[str, Any], name: str) -> bytes:
    """The same photo as the PDF's front page. Without it the email has a plain heading, so no error here matters."""
    try:
        cover = next((c for c in load_covers(project_root()) if c.name == name), None)
        if not cover:
            return b""
        bold, italic = serif_files(project_root())
        return email_banner(cover, cfg["publication"]["name"], cfg["publication"]["tagline"], bold, italic)
    except Exception as exc:  # noqa: BLE001 - a picture must never stop the paper
        log.warning("email photo skipped: %s", type(exc).__name__)
        return b""


def reminders_for(cfg: dict[str, Any], key: str) -> list[dict[str, str]]:
    """The notes set for this day in the settings. A mistake in one must never stop the paper."""
    out = []
    for r in cfg.get("reminders") or []:
        try:
            if key in [str(d) for d in r["days"]]:
                out.append({"text": str(r["text"]), "link": str(r.get("link") or ""), "button": str(r.get("button") or "Open")})
        except (KeyError, TypeError, AttributeError):
            log.warning("a reminder in the settings was skipped: it needs days and text")
    return out


def default_body(kind: str, headlines: list[str] | None = None, question: str = "",
                 reminders: list[dict[str, str]] | None = None) -> str:
    lines = ["Good morning!", ""]
    for r in reminders or []:
        lines += [f"REMINDER: {r['text']}"] + ([f"  {r['link']}"] if r["link"] else []) + [""]
    lines += ["Your edition is attached as a PDF.", ""]
    if kind == "sample":
        lines += ["This is a SAMPLE built from made-up test data, sent to check that the PDF and email work.", ""]
    if headlines:
        lines += ["On the front page today:"] + [f"  - {h}" for h in headlines[:5]] + [""]
    if question:
        lines += ["To think over:", f"  {question}", ""]
    lines += ["Tap any story in the PDF to open the original article.", "", "AI Over Coffee",
              "The AI world, one morning at a time."]
    return "\n".join(lines)


def deliver_edition(
    conn: sqlite3.Connection,
    cfg: dict[str, Any],
    key: str,
    *,
    settings: MailSettings | None = None,
    force: bool = False,
    headlines: list[str] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    connect_fn=connect,
) -> DeliverResult:
    row = conn.execute("SELECT * FROM editions WHERE edition_date = ?", (key,)).fetchone()
    if row is None or not row["pdf_path"] or not Path(row["pdf_path"]).is_file():
        return DeliverResult(key, "failed", "The PDF for this edition is missing, so there is nothing to send.", permanent=True)
    if row["status"] == "sent" and not force:
        return DeliverResult(key, "skipped", f"Already sent on {row['sent_at']}. Nothing was sent again (use --force to resend).")
    settings = settings or MailSettings.from_env()
    missing = settings.missing()
    if missing:
        return DeliverResult(key, "blocked", "Email is not set up yet (missing: " + ", ".join(missing) + "). Run: scripts/aoc setup",
                             permanent=True)

    digest = json.loads(row["digest"]) if row["digest"] else None      # editions built before schema v3 have none
    html, photo = None, b""
    notes = reminders_for(cfg, key) if row["kind"] == "real" else []
    if digest:
        headlines = [f"{h['title']}\n    {h['url']}" for h in digest["headlines"]] or headlines
        notebook = Notebook.load(project_root())
        link = notebook.link(key, private=True) if notebook.ready and row["kind"] == "real" else ""
        photo = _banner(cfg, digest.get("cover", ""))
        html = html_body(digest, row["kind"], cfg["publication"]["name"], cfg["publication"]["tagline"], link,
                         f"cid:{PHOTO_ID}" if photo else "", notes)
    question = ((digest or {}).get("question") or {}).get("text", "")
    msg = build_message(settings, Path(row["pdf_path"]), _subject(cfg, key, row["kind"], (digest or {}).get("subject", "")),
                        default_body(row["kind"], headlines, question, notes), html, photo)
    retry_cfg = cfg["email"]
    res = send_email(settings, msg, retries=int(retry_cfg["retries"]),
                     delays=tuple(float(d) for d in retry_cfg["retry_delays_seconds"]),
                     sleep=sleep, connect_fn=connect_fn)
    stamp = utc_now_iso()
    with conn:
        conn.execute("INSERT INTO delivery_log(edition_date, attempted_at, ok, error) VALUES (?,?,?,?)",
                     (key, stamp, 1 if res.ok else 0, res.error))
        if res.ok:
            conn.execute("UPDATE editions SET status='sent', sent_at=?, attempts=attempts+?, last_error=NULL "
                         "WHERE edition_date=?", (stamp, res.attempts, key))
        else:
            conn.execute("UPDATE editions SET status='send_failed', attempts=attempts+?, last_error=? "
                         "WHERE edition_date=?", (res.attempts, res.error, key))
    if res.ok:
        return DeliverResult(key, "sent", f"Sent to {', '.join(settings.recipients)} (attempt {res.attempts}).")
    return DeliverResult(key, "failed", f"{res.error} The PDF is kept; run  scripts/aoc retry  to try again later.",
                         permanent=res.permanent)


def retry_unsent(conn: sqlite3.Connection, cfg: dict[str, Any], now: datetime | None = None, **kw) -> list[DeliverResult]:
    """Send real editions that were built but never delivered (recent ones only)."""
    now = now or datetime.now(timezone.utc)
    days = int(cfg["email"]["retry_unsent_within_days"])
    since = (now - timedelta(days=days)).replace(microsecond=0).isoformat()
    rows = conn.execute(
        "SELECT edition_date FROM editions WHERE kind='real' AND status IN ('built','send_failed') "
        "AND built_at >= ? ORDER BY edition_date", (since,)).fetchall()
    return [deliver_edition(conn, cfg, r["edition_date"], **kw) for r in rows]
