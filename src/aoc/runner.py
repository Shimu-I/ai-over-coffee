"""The unattended jobs: `daily` (build and send the morning edition) and `tick` (hourly upkeep).

Exit codes, used by systemd:
  0  everything that could be done was done
  1  temporary trouble (network down, mail server unreachable): safe to try again soon
  3  needs a human (email not set up, login rejected, the paper cannot be built): do not retry
"""

from __future__ import annotations

import fcntl
import json
import logging
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, time as dtime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from .collectors.collect import CollectSummary, collect_all, load_probe_feeds
from .delivery.deliver import DeliverResult, deliver_edition, retry_unsent
from .delivery.reports import send_due_reports
from .editorial.pipeline import BuildError, build_edition, get_tz
from .maintenance import housekeeping
from .notebook import Notebook, NotebookError

log = logging.getLogger("aoc.runner")

OK, TEMPORARY, NEEDS_HUMAN = 0, 1, 3
CATCHUP_HOURS = 14          # a missed edition is still built and sent until this long after edition_time


@dataclass
class RunReport:
    exit_code: int = OK
    lines: list[str] = field(default_factory=list)

    def say(self, line: str, level: int = logging.INFO) -> None:
        self.lines.append(line)
        log.log(level, line)


@contextmanager
def run_lock(root: Path) -> Iterator[bool]:
    """Only one unattended job at a time (so two runs can never send the same email twice).
    Yields False if another run holds the lock. On a drive without lock support it runs anyway."""
    path = root / "data" / "aoc.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(path, "w")
    try:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        except OSError as exc:
            log.warning("could not lock %s (%s); continuing without a lock", path, exc)
        yield True
    finally:
        try:
            fcntl.flock(fh, fcntl.LOCK_UN)
        except OSError:
            pass
        fh.close()


def _collect(conn, cfg, root, report: RunReport) -> CollectSummary:
    summary = collect_all(conn, cfg, probe_feeds=load_probe_feeds(root))
    ok = sum(r.status in ("ok", "not_modified") for r in summary.results)
    tried = sum(r.status != "no_feed" for r in summary.results)
    report.say(f"collected: {summary.new_total} new articles; {ok} of {tried} sources answered "
               f"in {summary.elapsed:.1f}s")
    for r in summary.failed:
        report.say(f"  source {r.id} failed: {r.error}", logging.WARNING)
    return summary


def _all_sources_failed(summary: CollectSummary) -> bool:
    tried = [r for r in summary.results if r.status != "no_feed"]
    return bool(tried) and all(r.status == "error" for r in tried)


def _worst(a: int, b: int) -> int:
    order = {OK: 0, TEMPORARY: 1, NEEDS_HUMAN: 2}
    return a if order[a] >= order[b] else b


def _send(conn, cfg, key: str, headlines: list[str], report: RunReport, **kw) -> int:
    out: DeliverResult = deliver_edition(conn, cfg, key, headlines=headlines, **kw)
    if out.status in ("sent", "skipped"):
        report.say(out.message)
        return OK
    report.say(out.message, logging.ERROR)
    return NEEDS_HUMAN if out.permanent else TEMPORARY


def _restore_numbers(conn, root: Path, today: str, report: RunReport) -> None:
    """The history lives in a GitHub cache, which can be lost. The notebook knows every earlier paper, so the
    numbers go on from there instead of starting again at No. 1."""
    nb = Notebook.load(root)
    if not nb.ready:
        return
    try:
        days = [p["day"] for p in nb.call("nb_papers") if p["serial"] and p["day"] < today]
    except (NotebookError, KeyError, TypeError) as exc:
        report.say(f"earlier papers not checked ({exc})", logging.WARNING)
        return
    with conn:
        n = conn.executemany("INSERT OR IGNORE INTO editions(edition_date, status, kind) VALUES (?, 'sent', 'real')",
                             [(d,) for d in days]).rowcount
    if n > 0:
        report.say(f"{n} earlier paper(s) added back to the history")


def _news(conn, cfg: dict[str, Any], summary: CollectSummary) -> dict[str, Any]:
    """How the news sources are doing, for the health checker."""
    tried = [r for r in summary.results if r.status != "no_feed"]
    limit = int(cfg["health"]["source_failure_alert_after"])
    failing = [r["name"] for r in conn.execute("SELECT name FROM sources WHERE enabled = 1 AND consecutive_failures >= ? ORDER BY name", (limit,))]
    return {"id": "sources", "kind": "sources", "title": "News sources", "tried": len(tried),
            "ok": sum(r.status != "error" for r in tried), "failing": failing}


def _publish(conn, root: Path, key: str, report: RunReport, news: dict[str, Any]) -> None:
    """Put the edition in the reading notebook, if there is one."""
    nb = Notebook.load(root)
    if not nb.ready:
        return
    row = conn.execute("SELECT digest FROM editions WHERE edition_date = ?", (key,)).fetchone()
    items = json.loads(row["digest"] or "{}").get("items") if row else None
    if not items:
        return
    try:
        nb.call("nb_publish", d=key, items=[*items, news])
        report.say(f"notebook: {len(items)} items added for {key}")
    except NotebookError as exc:
        report.say(f"notebook not updated ({exc}); the paper itself is not affected", logging.WARNING)


def run_daily(conn: sqlite3.Connection, cfg: dict[str, Any], root: Path, now: datetime | None = None,
              send: bool = True, **deliver_kw) -> RunReport:
    report = RunReport()
    now = now or datetime.now(timezone.utc)
    report.say("daily run started")

    summary = _collect(conn, cfg, root, report)
    if _all_sources_failed(summary):
        report.say("every source failed (is the network down?); the edition was not built so it will not "
                   "be based on stale news. Will retry.", logging.ERROR)
        report.exit_code = TEMPORARY
        return report

    _restore_numbers(conn, root, now.astimezone(get_tz(cfg)).date().isoformat(), report)
    try:
        built = build_edition(conn, cfg, root, kind="real", now=now)
    except BuildError as exc:
        report.say(f"could not build the edition: {exc}", logging.ERROR)
        report.exit_code = NEEDS_HUMAN
        return report
    report.say(f"edition {built.key}: {'reused' if built.reused else 'built'}, {built.pages} pages, {built.story_count} stories")
    for note in built.notes:
        report.say("  " + note)

    _publish(conn, root, built.key, report, _news(conn, cfg, summary))
    code = _send(conn, cfg, built.key, built.headlines, report, **deliver_kw) if send else OK
    if not send:
        report.say("not emailed (--no-send)")
    for r in retry_unsent(conn, cfg, now=now, **deliver_kw) if send else []:
        if r.key != built.key:
            report.say(f"earlier edition {r.key}: {r.message}", logging.INFO if r.status in ("sent", "skipped") else logging.WARNING)
    if send:
        try:
            for line in send_due_reports(conn, cfg, root, now.astimezone(get_tz(cfg)).date()):
                report.say(line)
        except Exception as exc:  # noqa: BLE001 - a report must never fail the paper
            report.say(f"reading report skipped: {type(exc).__name__}", logging.WARNING)
    try:
        report.say("housekeeping: " + housekeeping(conn, cfg, root, now).summary())
    except Exception as exc:  # noqa: BLE001 - tidying must never fail the job
        report.say(f"housekeeping skipped: {exc}", logging.WARNING)
    report.exit_code = code
    report.say(f"daily run finished (exit {code})")
    return report


def edition_due(conn: sqlite3.Connection, cfg: dict[str, Any], now: datetime) -> bool:
    """Is today's edition overdue (past its time, not past the catch-up window, not yet sent)?"""
    tz = get_tz(cfg)
    local = now.astimezone(tz)
    h, m = (int(x) for x in str(cfg["schedule"]["edition_time"]).split(":"))
    due_at = datetime.combine(local.date(), dtime(h, m), tzinfo=tz)
    if not (due_at <= local <= due_at + timedelta(hours=CATCHUP_HOURS)):
        return False
    row = conn.execute("SELECT status FROM editions WHERE edition_date = ? AND kind = 'real'",
                       (local.date().isoformat(),)).fetchone()
    return row is None or row["status"] != "sent"


def run_tick(conn: sqlite3.Connection, cfg: dict[str, Any], root: Path, now: datetime | None = None,
             **deliver_kw) -> RunReport:
    """Hourly: if the morning edition is overdue, do the whole daily job; otherwise collect and
    send anything left unsent."""
    now = now or datetime.now(timezone.utc)
    if edition_due(conn, cfg, now):
        report = RunReport()
        report.say("tick: today's edition is overdue, running the daily job now")
        daily = run_daily(conn, cfg, root, now, **deliver_kw)
        daily.lines = report.lines + daily.lines
        return daily
    report = RunReport()
    report.say("tick started")
    summary = _collect(conn, cfg, root, report)
    for r in retry_unsent(conn, cfg, now=now, **deliver_kw):
        report.say(f"unsent edition {r.key}: {r.message}", logging.INFO if r.status in ("sent", "skipped") else logging.WARNING)
        if r.status not in ("sent", "skipped"):
            report.exit_code = _worst(report.exit_code, NEEDS_HUMAN if r.permanent else TEMPORARY)
    if _all_sources_failed(summary):
        report.exit_code = _worst(report.exit_code, TEMPORARY)
    report.say(f"tick finished (exit {report.exit_code})")
    return report
