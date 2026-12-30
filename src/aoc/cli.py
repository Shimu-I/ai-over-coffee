"""Command line entry point:  scripts/aoc <command>"""

from __future__ import annotations

import argparse
import getpass
import os
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import __version__, ui
from . import patches as patches_mod
from .config import (config_dir_env_path, db_path, env_file, env_file_is_private, load_config, load_env,
                     load_sources, parse_env_text, project_root)
from .db import SCHEMA_VERSION, current_version, init_db, sync_sources


def _open_db():
    root = project_root()
    cfg = load_config(root)
    conn = init_db(db_path(cfg, root))
    sync_sources(conn, load_sources(root))
    return root, cfg, conn


# ---- basics ----------------------------------------------------------------------

def cmd_init_db(_a: argparse.Namespace) -> int:
    root = project_root()
    cfg = load_config(root)
    path = db_path(cfg, root)
    conn = init_db(path)
    n = sync_sources(conn, load_sources(root))
    print(ui.ok(f"Database ready: {path}"))
    print(f"  schema version {current_version(conn)} (latest {SCHEMA_VERSION}), {n} sources synced")
    conn.close()
    return 0


def cmd_status(_a: argparse.Namespace) -> int:
    root, cfg, conn = _open_db()
    count = lambda sql: conn.execute(sql).fetchone()[0]  # noqa: E731
    print(f"{cfg['publication']['name']} v{__version__}   {root}")
    print(f"  sources   : {count('SELECT COUNT(*) FROM sources')} "
          f"({count('SELECT COUNT(*) FROM sources WHERE feed_url IS NULL')} without a feed URL)")
    print(f"  articles  : {count('SELECT COUNT(*) FROM articles')}")
    last = conn.execute("SELECT edition_date, status, kind FROM editions ORDER BY built_at DESC LIMIT 1").fetchone()
    print(f"  last build: {dict(last) if last else 'none yet'}")
    broken = conn.execute("SELECT id, consecutive_failures FROM sources WHERE consecutive_failures >= ?",
                          (int(cfg['health']['source_failure_alert_after']),)).fetchall()
    if broken:
        print(ui.warn("sources failing repeatedly: " + ", ".join(f"{b['id']} ({b['consecutive_failures']}x)" for b in broken)))
    conn.close()
    return 0


def cmd_patches(args: argparse.Namespace) -> int:
    root = project_root()
    rows, info = patches_mod.collect(root)
    print(patches_mod.render_text(rows, patches_mod.current_level(root), info))
    if args.write:
        print(f"\nLedger written: {patches_mod.write_ledger(root)}")
    return 0


# ---- setup wizard ------------------------------------------------------------------

def _write_env(path: Path, updates: dict[str, str]) -> None:
    """Update KEY=VALUE lines in place (keeping comments and other keys), created private (600)."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else [
        "# AI Over Coffee secrets. Keep private; never commit.", ""]
    done: set[str] = set()
    out = []
    for line in lines:
        key = line.split("=", 1)[0].strip() if "=" in line and not line.lstrip().startswith("#") else None
        if key in updates:
            out.append(f"{key}={updates[key]}")
            done.add(key)
        else:
            out.append(line)
    for key, val in updates.items():
        if key not in done:
            out.append(f"{key}={val}")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent == config_dir_env_path().parent:
        os.chmod(path.parent, 0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out).rstrip("\n") + "\n")
    os.chmod(path, 0o600)


def cmd_setup(args: argparse.Namespace) -> int:
    root = project_root()
    path = env_file(root)
    existing = parse_env_text(path.read_text(encoding="utf-8")) if path.exists() else {}
    print(ui.banner("Let's set up your morning email"))
    print("You'll need a Gmail address and an App Password (not your normal password).")
    print(ui.dim("Turn on 2-Step Verification in your Google Account, then create an App Password there.\n"))

    def ask(prompt: str, default: str = "") -> str:
        shown = f" [{default}]" if default else ""
        answer = input(f"{prompt}{shown}: ").strip()
        return answer or default

    recipient = args.recipient or ask("Where should the newspaper be delivered", existing.get("AOC_MAIL_TO", ""))
    sender = args.user or ask("Gmail address to send from (can be the same one)", existing.get("AOC_SMTP_USER", recipient))
    password = getpass.getpass("App Password (typing is hidden, Enter keeps the saved one): ").replace(" ", "").strip()
    password = password or existing.get("AOC_SMTP_PASSWORD", "")
    if not recipient or not sender or not password:
        print(ui.bad("Recipient, sender and password are all needed. Nothing was saved."))
        return 1

    updates = {
        "AOC_SMTP_HOST": existing.get("AOC_SMTP_HOST", "smtp.gmail.com"),
        "AOC_SMTP_PORT": existing.get("AOC_SMTP_PORT", "587"),
        "AOC_SMTP_USER": sender,
        "AOC_SMTP_PASSWORD": password,
        "AOC_MAIL_FROM": existing.get("AOC_MAIL_FROM", sender),
        "AOC_MAIL_TO": recipient,
    }
    _write_env(path, updates)
    print()
    print(ui.ok(f"Saved to {path}"))
    if path == config_dir_env_path():
        print(ui.dim("  (Your project drive can't keep files private, so the password lives in your home folder instead.)"))
    if env_file_is_private(root) is False:
        print(ui.warn("This file is still readable by other users on this machine. Move it to a drive that supports permissions."))
    print("\nNext:  scripts/aoc doctor --online     (checks everything)\n       scripts/aoc sample --send       (emails a test PDF)")
    return 0


# ---- doctor ------------------------------------------------------------------------

def cmd_doctor(args: argparse.Namespace) -> int:
    from .monitoring.doctor import run_doctor, summarize
    root = project_root()
    print(ui.banner("Checking the coffee machine"))
    checks = run_doctor(root, online=args.online)
    for c in checks:
        mark = {"ok": ui.ok, "warn": ui.warn, "fail": ui.bad}[c.status]
        print(mark(f"{c.name}: {c.detail}"))
        if c.fix and c.status != "ok":
            print(ui.dim(f"    fix: {c.fix}"))
    ok, warn, fail = summarize(checks)
    print()
    if fail:
        print(ui.bad(f"{fail} problem(s) to fix before the first edition."))
        return 1
    print(ui.ok("Ready to brew." + (f" ({warn} suggestion(s) above.)" if warn else "")))
    return 0


# ---- collect / build / send ----------------------------------------------------------

def _collect(conn, cfg, root, only=None):
    from .collectors.collect import collect_all, load_probe_feeds
    print(ui.coffee_line())

    def show(r):
        if r.status == "ok":
            line = ui.ok(f"{r.name:<26} {r.new:>3} new of {r.total:<3} {r.elapsed:4.1f}s")
        elif r.status == "not_modified":
            line = ui.ok(f"{r.name:<26} unchanged        {r.elapsed:4.1f}s")
        elif r.status == "no_feed":
            line = ui.dim(f"- {r.name:<26} no feed configured (run scripts/probe_sources.py)")
        else:
            line = ui.bad(f"{r.name:<26} {r.error}")
        print(line)

    summary = collect_all(conn, cfg, probe_feeds=load_probe_feeds(root), progress=show, only=only)
    print(f"\n{ui.bold(str(summary.new_total))} new articles from {len(summary.results)} sources in {summary.elapsed:.1f}s"
          + (f"; {len(summary.failed)} source(s) failed (they will be retried next run)" if summary.failed else ""))
    return summary


def cmd_collect(args: argparse.Namespace) -> int:
    root, cfg, conn = _open_db()
    only = set(args.only.split(",")) if args.only else None
    _collect(conn, cfg, root, only)
    conn.close()
    return 0


def _build_and_maybe_send(kind: str, args: argparse.Namespace, collect_first: bool = False) -> int:
    from .delivery.deliver import deliver_edition
    from .editorial.pipeline import BuildError, build_edition
    root, cfg, conn = _open_db()
    load_env(root)
    if collect_first:
        _collect(conn, cfg, root)
        print()
    print(ui.coffee_line())
    try:
        res = build_edition(conn, cfg, root, kind=kind, rebuild=getattr(args, "rebuild", False))
    except BuildError as exc:
        print(ui.bad(str(exc)))
        conn.close()
        return 1
    for note in res.notes:
        print(ui.dim("  " + note))
    verb = "Reused" if res.reused else "Brewed"
    print(ui.ok(f"{verb} {res.kind} edition: {res.pages} pages, {res.story_count} stories, {res.seconds:.2f}s"))
    print(f"  {res.path}")
    if res.kind == "real" and res.story_count == 0 and not res.reused:
        print(ui.warn("No stories cleared the bar. Run  scripts/aoc collect  first (and check  scripts/aoc status)."))
    if getattr(args, "open", False):
        try:
            subprocess.Popen(["xdg-open", str(res.path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            print(ui.warn("Could not open the PDF automatically."))
    code = 0
    if getattr(args, "send", False):
        out = deliver_edition(conn, cfg, res.key, headlines=res.headlines, force=getattr(args, "force", False))
        mark = {"sent": ui.ok, "skipped": ui.warn, "blocked": ui.warn, "failed": ui.bad}[out.status]
        print(mark(out.message))
        code = 0 if out.status in ("sent", "skipped") else 1
        if out.status == "sent":
            print(ui.cheer())
    conn.close()
    return code


def cmd_edition(args): return _build_and_maybe_send("real", args)
def cmd_preview(args): return _build_and_maybe_send("preview", args)
def cmd_sample(args): return _build_and_maybe_send("sample", args)
def cmd_brew(args): return _build_and_maybe_send("real", args, collect_first=True)


def cmd_retry(_a: argparse.Namespace) -> int:
    from .delivery.deliver import retry_unsent
    root, cfg, conn = _open_db()
    load_env(root)
    results = retry_unsent(conn, cfg)
    if not results:
        print(ui.ok("Nothing waiting to be sent."))
    for r in results:
        print((ui.ok if r.status == "sent" else ui.warn if r.status in ("skipped", "blocked") else ui.bad)(f"{r.key}: {r.message}"))
    conn.close()
    return 0 if all(r.status in ("sent", "skipped") for r in results) else 1


# ---- unattended jobs, health and schedule ------------------------------------------------

def _print_run(report) -> None:
    for line in report.lines:
        print(("  " + line.strip()) if line.startswith("  ") else ui.dim("- " + line))
    mark = {0: ui.ok, 1: ui.warn, 3: ui.bad}.get(report.exit_code, ui.bad)
    print(mark({0: "Done.", 1: "Temporary trouble; it will try again.", 3: "Needs your attention."}.get(report.exit_code, "Failed.")))


def _run_job(name: str, **kw) -> int:
    from .runner import run_daily, run_lock, run_tick
    root, cfg, conn = _open_db()
    load_env(root)
    with run_lock(root) as got:
        if not got:
            print(ui.warn("Another AI Over Coffee job is running right now, so this one did nothing."))
            conn.close()
            return 0
        report = (run_daily if name == "daily" else run_tick)(conn, cfg, root, **kw)
    _print_run(report)
    conn.close()
    return report.exit_code


def cmd_daily(args: argparse.Namespace) -> int: return _run_job("daily", send=not args.no_send)
def cmd_tick(_a: argparse.Namespace) -> int: return _run_job("tick")


def cmd_report(args: argparse.Namespace) -> int:
    from datetime import datetime, timedelta

    from .delivery.reports import send_report
    from .delivery.template import report_text
    from .editorial.pipeline import get_tz
    from .notebook import Notebook, NotebookError, make_report
    root = project_root()
    cfg = load_config(root)
    load_env(root)
    nb = Notebook.load(root)
    if not nb.ready:
        print(ui.warn("The reading notebook is not switched on here (it needs site/config.json and AOC_NOTES_KEY)."))
        return 1
    today = datetime.now(get_tz(cfg)).date()
    first = today.replace(day=1) if args.month else today - timedelta(days=6)
    try:
        r = make_report("month" if args.month else "week", first, today,
                        nb.call("nb_range", d1=first.isoformat(), d2=today.isoformat()))
    except NotebookError as exc:
        print(ui.bad(f"The notebook did not answer ({exc})."))
        return 1
    print(report_text(r))
    if args.send:
        error = send_report(cfg, nb, r)
        print(ui.bad(f"Not sent: {error}") if error else ui.ok("Sent."))
        return 1 if error else 0
    return 0


def cmd_sync(_a: argparse.Namespace) -> int:
    from .cloud import sync
    root = project_root()
    res = sync(load_config(root), root)
    print((ui.ok if res.ok else ui.warn)(res.message))
    return 0 if res.ok else 1


def cmd_health(args: argparse.Namespace) -> int:
    from . import scheduler
    from .monitoring.health import format_report, notify_if_needed, run_health
    if scheduler.cloud_mode():
        from .cloud import check
        root = project_root()
        print(ui.banner("Health check (cloud mode)"))
        problems = check(load_config(root), root)
        for p in problems:
            print(ui.warn(p))
        if not problems:
            print(ui.ok("The daily cloud run is on and your PDFs are up to date."))
        return 2 if problems else 0
    root, cfg, conn = _open_db()
    load_env(root)
    report = run_health(conn, cfg, root, scheduler_state=scheduler.timers_state())
    print(ui.banner("Health check"))
    print(format_report(report) if report.problems else ui.ok("Everything looks healthy."))
    if args.notify:
        print("\n" + ui.dim("alert email: " + notify_if_needed(cfg, root, report)))
    conn.close()
    return 2 if report.alerts else 0


def cmd_housekeeping(_a: argparse.Namespace) -> int:
    from .maintenance import housekeeping
    root, cfg, conn = _open_db()
    print(ui.ok(housekeeping(conn, cfg, root).summary()))
    conn.close()
    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    from . import scheduler
    root = project_root()
    cfg = load_config(root)
    if args.action == "install":
        res = scheduler.install(cfg, root, dry_run=args.dry_run, enable_linger=args.enable_linger,
                                jobs=scheduler.CLOUD_JOBS if args.cloud else scheduler.JOBS)
        for line in res.lines:
            print(line)
        if res.ok and not args.dry_run:
            print("\n" + ui.ok("New editions will arrive here by themselves." if args.cloud
                                 else "The paper will now brew itself every morning.") + "  Check anytime: scripts/aoc schedule status")
        return 0 if res.ok else 1
    if args.action == "uninstall":
        res = scheduler.uninstall()
        for line in res.lines:
            print(ui.ok(line))
        return 0
    jobs = scheduler.installed_jobs()
    state = scheduler.timers_state(jobs=jobs)
    if state == "unavailable":
        print(ui.warn("systemd user services are not available in this session."))
        return 1
    print(ui.banner("Schedule"))
    for row in scheduler.status(jobs=jobs):
        print(f"  {row['job']:<7} {row['enabled']:<14} {row['active']:<9} next: {row['next']:<34} last: {row['last_trigger']}")
        print(ui.dim(f"          last result: {row['last_result']} (exit {row['last_exit']})"))
    if jobs == scheduler.CLOUD_JOBS:
        return 0 if state == "active" else 1
    linger = scheduler.linger_enabled(scheduler.default_runner)
    print("\n" + (ui.ok("linger is on: runs even when you are logged out") if linger else
                  ui.warn("linger is off: run  loginctl enable-linger $USER  so it runs when you are logged out") if linger is False
                  else ui.dim("linger state unknown")))
    if state != "active":
        print(ui.warn("The schedule is not fully on. Run: scripts/aoc schedule install"))
        return 1
    return 0


# ---- checks ------------------------------------------------------------------

def cmd_check_links(_a: argparse.Namespace) -> int:
    from .collectors.feeds import user_agent
    from .learning.library import load_learning
    learning = load_learning(project_root())
    urls = sorted({r.url for c in learning.concepts for r in c.resources})

    def probe(url: str):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": user_agent()})
            with urllib.request.urlopen(req, timeout=12) as resp:
                resp.read(512)
                return url, resp.status, None
        except Exception as exc:  # noqa: BLE001
            return url, None, f"{type(exc).__name__}: {exc}"[:90]

    print(ui.banner(f"Checking {len(urls)} learning links"))
    bad = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        for url, status, err in pool.map(probe, urls):
            if err:
                bad += 1
                print(ui.bad(f"{url}  {err}"))
            else:
                print(ui.ok(f"{url}  {status}"))
    print(f"\n{len(urls) - bad} of {len(urls)} links work from this machine.")
    return 1 if bad else 0


LOGGED_COMMANDS = {"daily", "tick", "health", "housekeeping", "brew", "collect", "edition", "retry"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aoc", description="AI Over Coffee: the AI world, one morning at a time")
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name, help_, func, *flags):
        p = sub.add_parser(name, help=help_)
        for flag, kw in flags:
            p.add_argument(flag, **kw)
        p.set_defaults(func=func)
        return p

    send = ("--send", {"action": "store_true", "help": "email the PDF"})
    opn = ("--open", {"action": "store_true", "help": "open the PDF when done"})
    force = ("--force", {"action": "store_true", "help": "send even if already sent"})
    rebuild = ("--rebuild", {"action": "store_true", "help": "rebuild today's edition"})
    add("init-db", "create or migrate the database and sync sources", cmd_init_db)
    add("status", "short status summary", cmd_status)
    add("patches", "which patches are applied, committed and pushed", cmd_patches,
        ("--write", {"action": "store_true", "help": "also write .patch-history/LEDGER.md"}))
    add("setup", "interactive email setup", cmd_setup,
        ("--recipient", {"help": "skip the question and use this recipient"}),
        ("--user", {"help": "skip the question and use this sending address"}))
    add("doctor", "check that everything is ready", cmd_doctor,
        ("--online", {"action": "store_true", "help": "also test the mail server connection"}))
    add("collect", "fetch new articles from every source", cmd_collect,
        ("--only", {"help": "comma-separated source ids"}))
    add("edition", "build today's real edition", cmd_edition, send, opn, rebuild, force)
    add("preview", "build an edition from real news without using up the stories", cmd_preview, send, opn, force)
    add("sample", "build an edition from made-up test data (no news needed)", cmd_sample, send, opn, force)
    add("brew", "collect, build today's edition and optionally send it", cmd_brew, send, opn, rebuild, force)
    add("retry", "send editions that were built but not delivered", cmd_retry)
    add("daily", "collect, build and email today's edition (what the morning timer runs)", cmd_daily,
        ("--no-send", {"action": "store_true", "help": "build only, do not email"}))
    add("sync", "download editions built in the cloud to this machine", cmd_sync)
    add("report", "how your reading went: the last 7 days, or this month", cmd_report, send,
        ("--month", {"action": "store_true", "help": "this month so far"}))
    add("tick", "hourly upkeep: collect, send anything unsent, catch up a missed edition", cmd_tick)
    add("health", "check that everything is healthy", cmd_health,
        ("--notify", {"action": "store_true", "help": "email an alert if something needs attention (once a day)"}))
    add("housekeeping", "delete old PDFs, articles and logs", cmd_housekeeping)
    p_sched = sub.add_parser("schedule", help="switch the automatic morning schedule on or off")
    p_sched.add_argument("action", choices=["install", "uninstall", "status"])
    p_sched.add_argument("--dry-run", action="store_true", help="show what install would do, change nothing")
    p_sched.add_argument("--enable-linger", action="store_true", help="also run loginctl enable-linger")
    p_sched.add_argument("--cloud", action="store_true",
                         help="GitHub builds the paper; this machine only downloads it")
    p_sched.set_defaults(func=cmd_schedule)
    add("check-links", "verify the learning links still load", cmd_check_links)
    add("version", "print version", lambda _a: print(__version__) or 0)
    args = parser.parse_args(argv)
    if args.command in LOGGED_COMMANDS:
        try:
            from .logsetup import setup_logging
            setup_logging(project_root())
        except Exception:  # noqa: BLE001 - logging trouble must never stop the paper
            pass
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
