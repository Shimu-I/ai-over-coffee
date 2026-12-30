"""`aoc doctor`: check that everything needed for a daily edition is in place."""

from __future__ import annotations

import socket
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .. import config as cfgmod


@dataclass
class Check:
    name: str
    status: str   # ok | warn | fail
    detail: str
    fix: str = ""


def _ver(mod) -> str:
    return str(getattr(mod, "__version__", getattr(mod, "Version", "")))


def run_doctor(root: Path, online: bool = False, runner=None) -> list[Check]:
    checks: list[Check] = []
    add = lambda *a: checks.append(Check(*a))  # noqa: E731

    v = sys.version_info
    add("Python", "ok" if v >= (3, 10) else "fail", f"{v.major}.{v.minor}.{v.micro}",
        "" if v >= (3, 10) else "Python 3.10 or newer is required")
    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    add("Project environment", "ok" if in_venv else "warn",
        "running inside a virtual environment" if in_venv else "not running inside .venv",
        "" if in_venv else "Use scripts/aoc, which always uses the project's .venv")

    for name in ("yaml", "reportlab", "pypdf"):
        try:
            mod = __import__(name)
            add(f"Package {name}", "ok", _ver(mod))
        except ImportError:
            add(f"Package {name}", "fail", "not installed", "Run: .venv/bin/pip install -r requirements.txt")

    fonts = None
    try:
        from ..pdf.fonts import get_fonts
        fonts = get_fonts(root)
        liberation = fonts.serif_name.startswith("Liberation")
        add("Fonts", "ok" if liberation else "warn", f"{fonts.serif_name} + {fonts.sans_name}",
            "" if liberation else "Prettier type: sudo apt install fonts-liberation")
    except Exception as exc:  # noqa: BLE001
        add("Fonts", "fail", str(exc)[:200], "sudo apt install fonts-liberation fonts-dejavu")

    cfg = None
    try:
        cfg = cfgmod.load_config(root)
        n = len(cfgmod.load_sources(root))
        from ..learning.library import load_learning
        learning = load_learning(root)
        add("Config and content", "ok", f"{n} sources, {len(learning.concepts)} concepts, {sum(map(len, learning.brainstorm.values()))} brainstorming questions")
    except Exception as exc:  # noqa: BLE001
        add("Config and content", "fail", f"{type(exc).__name__}: {exc}"[:200], "Check config/*.yaml for typos")

    if cfg is not None:
        try:
            from ..db import current_version, init_db
            conn = init_db(cfgmod.db_path(cfg, root))
            arts = conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
            eds = conn.execute("SELECT COUNT(*) FROM editions WHERE kind='real'").fetchone()[0]
            add("Database", "ok", f"schema v{current_version(conn)}, {arts} articles, {eds} editions")
            conn.close()
        except Exception as exc:  # noqa: BLE001
            add("Database", "fail", f"{type(exc).__name__}: {exc}"[:200], "Run: scripts/aoc init-db")

    env_path = cfgmod.env_file(root)
    cfgmod.load_env(root)
    if not env_path.exists():
        add("Email settings", "warn", "no settings file yet", "Run: scripts/aoc setup")
    else:
        from ..delivery.mailer import MailSettings
        missing = MailSettings.from_env().missing()
        private = cfgmod.env_file_is_private(root)
        where = f"{env_path}"
        if missing:
            add("Email settings", "warn", f"{where} is missing: {', '.join(missing)}", "Run: scripts/aoc setup")
        elif private is False:
            add("Email settings", "warn", f"complete, but {where} is readable by other users",
                f"Run: chmod 600 {where}  (or move it to ~/.config/ai-over-coffee/env if this drive ignores permissions)")
        else:
            add("Email settings", "ok", f"complete, stored privately in {where}")

    try:
        from .. import scheduler
        run = runner or scheduler.default_runner
        cloud = runner is None and scheduler.cloud_mode()
        state = scheduler.timers_state(run, scheduler.CLOUD_JOBS if cloud else scheduler.JOBS)
        if state == "active" and cloud:
            add("Schedule", "ok", "cloud mode: GitHub builds the paper, this machine downloads it")
        elif state == "active":
            linger = scheduler.linger_enabled(run)
            if linger is False:
                add("Schedule", "warn", "morning timers are on, but only while you are logged in",
                    "Run: loginctl enable-linger $USER")
            else:
                add("Schedule", "ok", "morning timers are on (collect hourly, edition and health checks each morning)")
        elif state == "unavailable":
            add("Schedule", "warn", "systemd user services are not available in this session", "")
        else:
            add("Schedule", "warn", "the automatic morning schedule is not switched on", "Run: scripts/aoc schedule install")
    except Exception as exc:  # noqa: BLE001
        add("Schedule", "warn", f"could not check: {exc}"[:150], "")

    if fonts is not None and cfg is not None:
        try:
            from ..editorial import compose, fixtures
            from ..editorial.pipeline import get_tz, validate_pdf
            from ..learning.library import load_learning
            from ..pdf.render import PAGES, build_pdf
            learning = load_learning(root)
            now = datetime.now(timezone.utc)
            tz = get_tz(cfg)
            ed = compose.compose_edition(fixtures.sample_selection(now), learning, cfg,
                                         now.astimezone(tz).date(), None, "sample", compose.LIMIT_STEPS[0])
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "selftest.pdf"
                t0 = time.monotonic()
                pages = build_pdf(ed, path, fonts, tz)
                ms = (time.monotonic() - t0) * 1000
                problems = validate_pdf(path, PAGES, ed.publication)
            if pages == PAGES and not problems:
                add("PDF self-test", "ok", f"{PAGES} pages, text readable, built in {ms:.0f} ms")
            else:
                add("PDF self-test", "fail", f"{pages} pages; {'; '.join(problems)}", "Run: scripts/aoc sample --open")
        except Exception as exc:  # noqa: BLE001
            add("PDF self-test", "fail", f"{type(exc).__name__}: {exc}"[:200], "Run: scripts/aoc sample")

    if online:
        from ..delivery.mailer import MailSettings
        s = MailSettings.from_env()
        try:
            socket.create_connection((s.host, s.port or 587), timeout=6).close()
            add("Mail server reachable", "ok", f"{s.host}:{s.port}")
        except OSError as exc:
            add("Mail server reachable", "fail", f"{s.host}:{s.port} - {exc}", "Check your internet connection or firewall")
    return checks


def summarize(checks: list[Check]) -> tuple[int, int, int]:
    return (sum(c.status == "ok" for c in checks), sum(c.status == "warn" for c in checks),
            sum(c.status == "fail" for c in checks))
