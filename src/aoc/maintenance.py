"""Housekeeping: keep disk use bounded without ever touching anything still needed."""

from __future__ import annotations

import logging
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .config import output_dir

log = logging.getLogger("aoc.maintenance")
SAMPLE_KEEP_DAYS = 7
RUN_LOG_KEEP_DAYS = 90


@dataclass
class HousekeepingResult:
    pdfs_removed: int = 0
    articles_removed: int = 0
    runs_removed: int = 0
    log_files_removed: int = 0
    bytes_freed: int = 0

    def summary(self) -> str:
        mb = self.bytes_freed / 1_000_000
        return (f"removed {self.pdfs_removed} old PDF(s), {self.articles_removed} old article(s), "
                f"{self.runs_removed} old run record(s), {self.log_files_removed} old log file(s); freed {mb:.1f} MB")


def _remove(path: Path, result: HousekeepingResult) -> bool:
    try:
        size = path.stat().st_size
        path.unlink()
        result.bytes_freed += size
        return True
    except OSError as exc:
        log.warning("could not delete %s: %s", path, exc)
        return False


def housekeeping(conn: sqlite3.Connection, cfg: dict[str, Any], root: Path, now: datetime | None = None) -> HousekeepingResult:
    now = now or datetime.now(timezone.utc)
    ret = cfg["retention"]
    result = HousekeepingResult()

    # 1. old PDFs. Real editions after keep_pdfs_days; samples and previews after a week.
    cutoffs = {"real": now - timedelta(days=int(ret["keep_pdfs_days"])),
               "sample": now - timedelta(days=SAMPLE_KEEP_DAYS), "preview": now - timedelta(days=SAMPLE_KEEP_DAYS)}
    for row in conn.execute("SELECT edition_date, kind, pdf_path, built_at FROM editions").fetchall():
        built = row["built_at"]
        if not built or datetime.fromisoformat(built) >= cutoffs.get(row["kind"], cutoffs["real"]):
            continue
        if row["pdf_path"] and Path(row["pdf_path"]).is_file():
            if _remove(Path(row["pdf_path"]), result):
                result.pdfs_removed += 1
        if row["kind"] != "real":     # real editions stay in the history table; throwaways do not
            with conn:
                conn.execute("DELETE FROM delivery_log WHERE edition_date = ?", (row["edition_date"],))
                conn.execute("DELETE FROM editions WHERE edition_date = ?", (row["edition_date"],))
    out = output_dir(cfg, root)
    if out.is_dir():
        for p in out.glob("*.building.pdf"):           # leftovers from a crashed build
            if time.time() - p.stat().st_mtime > 3600:
                _remove(p, result)

    # 2. old articles (items older than 14 days are never re-stored, so this cannot cause repeats)
    cutoff = (now - timedelta(days=int(ret["keep_article_text_days"]))).isoformat()
    with conn:
        conn.execute("DELETE FROM article_seen WHERE article_id IN (SELECT id FROM articles "
                     "WHERE COALESCE(published_at, fetched_at) < ?)", (cutoff,))
        cur = conn.execute("DELETE FROM articles WHERE COALESCE(published_at, fetched_at) < ?", (cutoff,))
        result.articles_removed = cur.rowcount or 0
        cur = conn.execute("DELETE FROM collection_runs WHERE started_at < ?",
                           ((now - timedelta(days=RUN_LOG_KEEP_DAYS)).isoformat(),))
        result.runs_removed = cur.rowcount or 0

    # 3. rotated log files older than keep_logs_days
    logs = Path(cfg["paths"]["logs_dir"])
    logs = logs if logs.is_absolute() else root / logs
    if logs.is_dir():
        limit = time.time() - int(ret["keep_logs_days"]) * 86400
        for p in logs.glob("aoc.log.*"):
            if p.stat().st_mtime < limit and _remove(p, result):
                result.log_files_removed += 1

    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.execute("PRAGMA optimize")
    except sqlite3.Error as exc:
        log.warning("database tidy-up skipped: %s", exc)
    log.info("housekeeping: %s", result.summary())
    return result
