"""Collect new articles from every enabled source, concurrently, into SQLite."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from ..db import utc_now_iso
from ..processing.text import normalize_url, shorten
from .feeds import FeedParseError, fetch_source, parse_source

SUMMARY_STORE_CHARS = 1500


@dataclass
class SourceResult:
    id: str
    name: str
    status: str  # ok | not_modified | error | no_feed
    new: int = 0
    total: int = 0
    elapsed: float = 0.0
    error: str | None = None
    feed_url: str | None = None


@dataclass
class CollectSummary:
    results: list[SourceResult] = field(default_factory=list)
    elapsed: float = 0.0

    @property
    def new_total(self) -> int:
        return sum(r.new for r in self.results)

    @property
    def failed(self) -> list[SourceResult]:
        return [r for r in self.results if r.status == "error"]


def load_probe_feeds(root: Path) -> dict[str, str]:
    """Feeds discovered by scripts/probe_sources.py for sources that declare none."""
    path = root / "data" / "probe_report.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {
        r["id"]: r["feed_url"]
        for r in data.get("results", [])
        if r.get("status") == "ok_discovered" and r.get("feed_url")
    }


def _insert_items(conn: sqlite3.Connection, row: sqlite3.Row, items, now: datetime, cfg: dict[str, Any]) -> int:
    max_age = timedelta(days=int(cfg["collect"]["max_age_days"]))
    fetched = now.replace(microsecond=0).isoformat()
    new = 0
    for item in items[: int(cfg["collect"]["max_items_per_feed"])]:
        published = item.published
        if published and published > now + timedelta(days=1):
            published = None  # a date in the future is a feed bug; trust fetch time instead
        if published and now - published > max_age:
            continue
        url_norm = normalize_url(item.url)
        summary = shorten(item.summary, SUMMARY_STORE_CHARS) if item.summary else ""
        digest = hashlib.sha1(f"{item.title}\n{summary}".encode()).hexdigest()
        cur = conn.execute(
            """INSERT OR IGNORE INTO articles
               (source_id, url, url_norm, title, summary, author, published_at, fetched_at, content_hash)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (row["id"], item.url, url_norm, item.title, summary, item.author or None,
             published.replace(microsecond=0).isoformat() if published else None, fetched, digest),
        )
        if cur.rowcount:
            new += 1
        else:
            existing = conn.execute(
                "SELECT id, source_id FROM articles WHERE url_norm = ?", (url_norm,)
            ).fetchone()
            if existing and existing["source_id"] != row["id"]:
                conn.execute(
                    "INSERT OR IGNORE INTO article_seen(article_id, source_id, seen_at) VALUES (?,?,?)",
                    (existing["id"], row["id"], fetched),
                )
    return new


def collect_all(
    conn: sqlite3.Connection,
    cfg: dict[str, Any],
    *,
    probe_feeds: dict[str, str] | None = None,
    now: datetime | None = None,
    progress: Callable[[SourceResult], None] | None = None,
    only: set[str] | None = None,
    fetcher=fetch_source,
) -> CollectSummary:
    now = now or datetime.now(timezone.utc)
    probe_feeds = probe_feeds or {}
    t0 = time.monotonic()
    summary = CollectSummary()

    rows = conn.execute("SELECT * FROM sources WHERE enabled = 1 ORDER BY id").fetchall()
    if only:
        rows = [r for r in rows if r["id"] in only]

    def done(res: SourceResult) -> None:
        summary.results.append(res)
        if progress:
            progress(res)

    jobs = {}
    workers = max(1, int(cfg["collect"]["workers"]))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for row in rows:
            url = row["feed_url"] or probe_feeds.get(row["id"])
            if not url:
                done(SourceResult(row["id"], row["name"], "no_feed"))
                continue
            fut = pool.submit(
                fetcher, url, row["etag"], row["last_modified"],
                float(cfg["collect"]["timeout_seconds"]), int(cfg["collect"]["retries"]),
            )
            jobs[fut] = (row, url)

        for fut in as_completed(jobs):
            row, url = jobs[fut]
            started = utc_now_iso()
            res = SourceResult(row["id"], row["name"], "error", feed_url=url)
            fetched = None
            try:
                fetched = fut.result()
                res.elapsed = fetched.elapsed
                if fetched.not_modified:
                    res.status = "not_modified"
                elif fetched.error:
                    res.error = fetched.error
                else:
                    items = parse_source(fetched.body, url)
                    res.total = len(items)
                    res.new = _insert_items(conn, row, items, now, cfg)
                    res.status = "ok"
            except FeedParseError as exc:
                res.error = f"parse: {exc}"[:300]
            except Exception as exc:  # noqa: BLE001 - one bad source must never stop the run
                res.error = f"{type(exc).__name__}: {exc}"[:300]

            stamp = utc_now_iso()
            with conn:
                if res.status in ("ok", "not_modified"):
                    conn.execute(
                        """UPDATE sources SET consecutive_failures = 0, last_error = NULL,
                           last_checked_at = ?, last_ok_at = ?,
                           etag = COALESCE(?, etag), last_modified = COALESCE(?, last_modified),
                           last_new_item_at = CASE WHEN ? > 0 THEN ? ELSE last_new_item_at END
                           WHERE id = ?""",
                        (stamp, stamp,
                         None if res.status == "not_modified" else fetched.etag,
                         None if res.status == "not_modified" else fetched.last_modified,
                         res.new, stamp, row["id"]),
                    )
                else:
                    conn.execute(
                        """UPDATE sources SET consecutive_failures = consecutive_failures + 1,
                           last_error = ?, last_checked_at = ? WHERE id = ?""",
                        (res.error, stamp, row["id"]),
                    )
                conn.execute(
                    """INSERT INTO collection_runs(source_id, started_at, finished_at, status, new_articles, error)
                       VALUES (?,?,?,?,?,?)""",
                    (row["id"], started, stamp, res.status, res.new, res.error),
                )
            done(res)

    summary.results.sort(key=lambda r: r.id)
    summary.elapsed = time.monotonic() - t0
    return summary
