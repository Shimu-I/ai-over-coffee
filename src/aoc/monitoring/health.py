"""Health checks. `aoc health` shows them; `aoc health --notify` also emails an alert, but only
when something needs you, and at most once a day for the same set of problems."""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import sqlite3
import time as _time
from dataclasses import dataclass, field
from datetime import datetime, time as dtime, timedelta, timezone
from pathlib import Path
from typing import Any

from ..collectors.collect import load_probe_feeds
from ..delivery.mailer import MailSettings, build_plain_message, connect, send_email
from ..editorial.pipeline import get_tz

log = logging.getLogger("aoc.health")


@dataclass
class Problem:
    level: str            # alert (needs you) | warn (worth a look)
    key: str
    message: str
    fix: str = ""


@dataclass
class HealthReport:
    checked_at: datetime
    problems: list[Problem] = field(default_factory=list)

    @property
    def alerts(self) -> list[Problem]:
        return [p for p in self.problems if p.level == "alert"]

    @property
    def warnings(self) -> list[Problem]:
        return [p for p in self.problems if p.level == "warn"]


def _iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _h(seconds: float) -> str:
    hours = seconds / 3600
    return f"{hours:.0f} hours" if hours >= 2 else f"{seconds / 60:.0f} minutes"


def run_health(
    conn: sqlite3.Connection,
    cfg: dict[str, Any],
    root: Path,
    now: datetime | None = None,
    scheduler_state: str | None = None,
) -> HealthReport:
    now = now or datetime.now(timezone.utc)
    hc = cfg["health"]
    tz = get_tz(cfg)
    report = HealthReport(now)
    add = lambda *a: report.problems.append(Problem(*a))  # noqa: E731

    # 1. is news being collected at all?
    interval_min = int(cfg["schedule"]["collect_every_minutes"])
    stale_h = hc.get("collect_stale_hours") or max(3.0, 3 * interval_min / 60)
    last = _iso(conn.execute("SELECT MAX(finished_at) AS t FROM collection_runs WHERE status IN ('ok','not_modified')")
                .fetchone()["t"])
    if last is None:
        add("warn", "no_collection_yet", "No news has been collected yet.", "scripts/aoc collect")
    else:
        age = (now - last).total_seconds()
        if age > stale_h * 3600:
            add("alert", "collection_stale",
                f"No successful news collection for {_h(age)} (it should run every {interval_min} minutes).",
                "Is the laptop off or asleep, or the schedule stopped? Run: scripts/aoc schedule status")

    # 2. sources
    rows = conn.execute("SELECT id, name, feed_url, consecutive_failures, last_error, last_ok_at, last_new_item_at "
                        "FROM sources WHERE enabled = 1").fetchall()
    threshold = int(hc["source_failure_alert_after"])
    failing = [r for r in rows if r["consecutive_failures"] >= threshold]
    if failing:
        names = "; ".join(f"{r['name']} ({r['consecutive_failures']}x: {(r['last_error'] or '?')[:60]})" for r in failing[:5])
        more = f" and {len(failing) - 5} more" if len(failing) > 5 else ""
        add("warn", "sources_failing", f"{len(failing)} source(s) keep failing: {names}{more}.",
            "Run scripts/probe_sources.py to see which feeds still work")
    quiet_days = int(hc["quiet_source_days"])
    silent = []
    for r in rows:
        ok = _iso(r["last_ok_at"])
        if not ok or (now - ok) > timedelta(days=3):
            continue
        first = _iso(conn.execute("SELECT MIN(started_at) AS t FROM collection_runs WHERE source_id = ?", (r["id"],))
                     .fetchone()["t"])
        if not first or (now - first) < timedelta(days=quiet_days):
            continue
        newest = _iso(r["last_new_item_at"])
        if newest is None or (now - newest) > timedelta(days=quiet_days):
            silent.append(r["name"])
    if silent:
        add("warn", "sources_silent", f"Answering but no new items for {quiet_days}+ days: {', '.join(silent[:6])}.",
            "The feed may have moved. Run scripts/probe_sources.py")
    probe = load_probe_feeds(root)
    nofeed = [r["name"] for r in rows if not r["feed_url"] and r["id"] not in probe]
    if nofeed:
        add("warn", "sources_without_feed", f"{len(nofeed)} source(s) have no feed and are not being read: "
            f"{', '.join(nofeed[:5])}{'...' if len(nofeed) > 5 else ''}.", "Run scripts/probe_sources.py")

    # 3. today's edition
    local = now.astimezone(tz)
    h, m = (int(x) for x in str(cfg["schedule"]["edition_time"]).split(":"))
    due_at = datetime.combine(local.date(), dtime(h, m), tzinfo=tz)
    grace = timedelta(minutes=int(hc["edition_grace_minutes"]))
    today = local.date().isoformat()
    if local >= due_at + grace:
        row = conn.execute("SELECT status, last_error FROM editions WHERE edition_date = ? AND kind = 'real'",
                           (today,)).fetchone()
        if row is None:
            add("alert", "edition_missing", f"Today's edition has not been built (it was due at {h:02d}:{m:02d}).",
                "Run: scripts/aoc brew --send")
        elif row["status"] != "sent":
            why = f" ({row['last_error'][:80]})" if row["last_error"] else ""
            add("alert", "edition_unsent", f"Today's edition is built but was not delivered{why}.",
                "Run: scripts/aoc retry   (or scripts/aoc setup if email is not set up)")
    days = int(cfg["email"]["retry_unsent_within_days"])
    older = conn.execute(
        "SELECT edition_date FROM editions WHERE kind='real' AND status IN ('built','send_failed') "
        "AND edition_date <> ? AND built_at >= ? AND built_at <= ?",
        (today, (now - timedelta(days=days)).isoformat(), (now - timedelta(hours=2)).isoformat())).fetchall()
    if older:
        add("alert", "edition_unsent_old", "Earlier edition(s) were never delivered: "
            + ", ".join(r["edition_date"] for r in older) + ".", "Run: scripts/aoc retry")

    # 4. gaps in coverage (rolling backfill means feeds are re-read in full, but a long pause can still lose items)
    gap = timedelta(hours=float(hc["gap_hours"]))
    stamps = sorted(t for t in (_iso(r["finished_at"]) for r in conn.execute(
        "SELECT finished_at FROM collection_runs WHERE status IN ('ok','not_modified') AND finished_at >= ?",
        ((now - timedelta(days=7)).isoformat(),))) if t)
    gaps = [(a, b) for a, b in zip(stamps, stamps[1:]) if b - a > gap and b >= now - timedelta(days=3)]
    if gaps:
        fmt = lambda d: d.astimezone(tz).strftime("%a %H:%M")  # noqa: E731
        spans = "; ".join(f"{fmt(a)} to {fmt(b)} ({_h((b - a).total_seconds())})" for a, b in gaps[:3])
        add("warn", "coverage_gap", f"News collection paused: {spans}. Items that left a feed during the pause "
            "may have been missed; everything still in the feeds was picked up afterwards.", "")

    # 5. the database itself, and the disk
    try:
        if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            add("alert", "database_damaged", "The database failed its integrity check.",
                "Copy data/aoc.db somewhere safe, then run scripts/aoc init-db to start a fresh one")
    except sqlite3.DatabaseError as exc:
        add("alert", "database_damaged", f"The database cannot be read: {exc}", "Copy data/aoc.db aside; run scripts/aoc init-db")
    try:
        free_mb = shutil.disk_usage(root).free / 1_000_000
        if free_mb < float(hc["disk_alert_mb"]):
            add("alert", "disk_full", f"Only {free_mb:.0f} MB of disk space is free.", "Free some space; old PDFs are in output/")
        elif free_mb < float(hc["disk_warn_mb"]):
            add("warn", "disk_low", f"Disk space is getting low ({free_mb:.0f} MB free).", "")
    except OSError:
        pass

    # 6. is the schedule installed?
    if scheduler_state in ("inactive", "partial"):
        add("warn", "scheduler_off", "The automatic schedule is not fully switched on.", "Run: scripts/aoc schedule install")
    return report


def signature(report: HealthReport) -> str:
    return hashlib.sha1("|".join(sorted(p.key for p in report.alerts)).encode()).hexdigest()[:12]


def format_report(report: HealthReport) -> str:
    if not report.problems:
        return "Everything looks healthy."
    lines = []
    for p in report.alerts + report.warnings:
        lines.append(f"{'ALERT' if p.level == 'alert' else 'note '}  {p.message}")
        if p.fix:
            lines.append(f"       fix: {p.fix}")
    return "\n".join(lines)


def alert_body(report: HealthReport) -> str:
    out = ["AI Over Coffee needs your attention.", ""]
    for p in report.alerts:
        out.append(f"- {p.message}")
        if p.fix:
            out.append(f"  Fix: {p.fix}")
    if report.warnings:
        out += ["", "Also worth a look:"] + [f"- {p.message}" for p in report.warnings]
    out += ["", "Run  scripts/aoc health  on your machine for the full picture.",
            "You will not get another alert for the same problem for 24 hours."]
    return "\n".join(out)


def notify_if_needed(
    cfg: dict[str, Any],
    root: Path,
    report: HealthReport,
    *,
    now: datetime | None = None,
    settings: MailSettings | None = None,
    send_fn=None,
    connect_fn=None,
    sleep=_time.sleep,
) -> str:
    """Email the alerts, once per day per set of problems. Returns what happened."""
    now = now or datetime.now(timezone.utc)
    state_path = root / "data" / "health_state.json"
    if not report.alerts:
        try:
            state_path.unlink(missing_ok=True)       # recovered: a future problem should alert again
        except OSError:
            pass
        return "no alerts"
    sig = signature(report)
    state: dict[str, str] = {}
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    last = _iso(state.get("alerted_at"))
    repeat = timedelta(hours=float(cfg["health"]["alert_repeat_hours"]))
    if state.get("signature") == sig and last and now - last < repeat:
        return "already alerted"
    settings = settings or MailSettings.from_env()
    if settings.missing():
        log.warning("alerts exist but email is not set up, so no alert email was sent")
        return "email not set up"
    msg = build_plain_message(settings, "AI Over Coffee needs attention", alert_body(report))
    res = (send_fn or send_email)(settings, msg, retries=int(cfg["email"]["retries"]),
                                  delays=tuple(float(d) for d in cfg["email"]["retry_delays_seconds"]),
                                  sleep=sleep, connect_fn=connect_fn or connect)
    if not res.ok:
        log.error("alert email failed: %s", res.error)
        return f"alert email failed: {res.error}"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps({"signature": sig, "alerted_at": now.isoformat()}), encoding="utf-8")
    log.info("alert email sent for: %s", ", ".join(p.key for p in report.alerts))
    return "alert email sent"
