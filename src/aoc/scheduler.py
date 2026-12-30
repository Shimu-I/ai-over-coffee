"""Turn the settings in config.yaml into systemd *user* timers, and manage them.

Three jobs, each a oneshot service with a timer:
  aoc-tick   hourly   collect news, send anything unsent, catch up a missed edition
  aoc-daily  morning  collect, build and email today's edition
  aoc-health morning  check everything and email an alert only if something needs you

Timers use Persistent=true, so a run missed while the laptop was off or asleep happens as soon as
it is back. Everything here is built from plain text, so it can be tested without systemd; the
real systemctl calls go through an injectable `runner`.
"""

from __future__ import annotations

import getpass
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

Runner = Callable[[list[str]], tuple[int, str, str]]


def default_runner(cmd: list[str]) -> tuple[int, str, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        return p.returncode, p.stdout, p.stderr
    except FileNotFoundError:
        return 127, "", f"{cmd[0]}: command not found"
    except subprocess.TimeoutExpired:
        return 124, "", "timed out"


@dataclass(frozen=True)
class Job:
    name: str
    description: str
    command: str
    timeout: str
    restart: bool = False       # retry a failed run every 5 minutes (at most 6 times an hour)
    delay_seconds: int = 0


JOBS = (
    Job("tick", "collect the news, send anything unsent, catch up a missed edition", "tick", "20min", False, 120),
    Job("daily", "build and email the morning edition", "daily", "30min", True, 0),
    Job("health", "check that everything is healthy and alert only if not", "health --notify", "10min", False, 0),
)
# Cloud mode: GitHub builds the paper, this machine only fetches it.
CLOUD_JOBS = (Job("sync", "download new editions built in the cloud", "sync", "10min", False, 60),)
TIMER_NAMES = [f"aoc-{j.name}.timer" for j in JOBS]


def timer_names(jobs: tuple[Job, ...]) -> list[str]:
    return [f"aoc-{j.name}.timer" for j in jobs]


def cloud_mode(target_dir: Path | None = None) -> bool:
    return ((target_dir or unit_dir()) / "aoc-sync.timer").is_file()


def installed_jobs() -> tuple[Job, ...]:
    return CLOUD_JOBS if cloud_mode() else JOBS


def unit_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "systemd" / "user"


def _tz_suffix(cfg: dict[str, Any]) -> str:
    name = str(cfg["schedule"].get("timezone", "")).strip()
    try:
        ZoneInfo(name)
    except Exception:  # noqa: BLE001 - unknown zone: fall back to the machine's own time zone
        return ""
    return f" {name}"


def _hhmm(value: str, default: str) -> str:
    try:
        h, m = str(value).split(":")
        return f"{int(h):02d}:{int(m):02d}"
    except ValueError:
        return default


def calendar_specs(cfg: dict[str, Any]) -> dict[str, str]:
    tz = _tz_suffix(cfg)
    n = int(cfg["schedule"]["collect_every_minutes"])
    if n >= 60:
        hours = n // 60
        tick = "*-*-* *:07:00" if hours <= 1 else f"*-*-* 0/{hours}:07:00"
    elif n > 0 and 60 % n == 0:
        tick = f"*-*-* *:0/{n}:00"
    else:
        tick = "*-*-* *:07:00"
    return {
        "tick": tick,
        "daily": f"*-*-* {_hhmm(cfg['schedule']['edition_time'], '06:30')}:00{tz}",
        "health": f"*-*-* {_hhmm(cfg['schedule']['health_check_time'], '08:00')}:00{tz}",
    }


SYNC_SPEC = "*-*-* *:37:00"      # hourly; costs one small request when there is nothing new


def _esc(text: str) -> str:
    return text.replace("%", "%%").replace("$", "$$")


def _quote(text: str) -> str:
    return '"' + _esc(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_units(cfg: dict[str, Any], root: Path, jobs: tuple[Job, ...] = JOBS) -> dict[str, str]:
    """File name -> file text: one service and one timer per job."""
    specs = {**calendar_specs(cfg), "sync": SYNC_SPEC}
    script = root / "scripts" / "aoc"
    files: dict[str, str] = {}
    for job in jobs:
        unit = ["[Unit]", f"Description=AI Over Coffee: {job.description}"]
        if job.restart:
            unit += ["StartLimitIntervalSec=3600", "StartLimitBurst=6"]
        service = unit + [
            "",
            "[Service]",
            "Type=oneshot",
            f"WorkingDirectory={_esc(str(root))}",
            f"Environment={_quote('AOC_HOME=' + str(root))}",
            "Environment=PYTHONUNBUFFERED=1",
            # run through bash so it also works from a drive mounted noexec
            f"ExecStart=/bin/bash {_quote(str(script))} {job.command}",
            "Nice=10",
            f"TimeoutStartSec={job.timeout}",
        ]
        if job.restart:
            # 1 = temporary trouble (network, mail server): try again. 3 = needs a human: do not retry.
            service += ["Restart=on-failure", "RestartSec=300", "RestartPreventExitStatus=3"]
        files[f"aoc-{job.name}.service"] = "\n".join(service) + "\n"

        timer = [
            "[Unit]",
            f"Description=AI Over Coffee: {job.name} schedule",
            "",
            "[Timer]",
            f"OnCalendar={specs[job.name]}",
            "Persistent=true",
            *(["OnStartupSec=2min"] if job.name == "sync" else []),      # soon after logging in
            f"RandomizedDelaySec={job.delay_seconds}",
            "AccuracySec=30s",
            f"Unit=aoc-{job.name}.service",
            "",
            "[Install]",
            "WantedBy=timers.target",
        ]
        files[f"aoc-{job.name}.timer"] = "\n".join(timer) + "\n"
    return files


@dataclass
class ActionResult:
    ok: bool
    lines: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)

    def say(self, line: str) -> None:
        self.lines.append(line)


def validate_calendar(spec: str, runner: Runner) -> tuple[bool | None, str]:
    """True/False from systemd itself; None if systemd-analyze is not available."""
    rc, out, err = runner(["systemd-analyze", "calendar", spec])
    if rc == 127:
        return None, "systemd-analyze not available"
    if rc != 0:
        return False, (err or out).strip().splitlines()[0] if (err or out).strip() else "rejected"
    return True, ""


def linger_enabled(runner: Runner) -> bool | None:
    rc, out, _ = runner(["loginctl", "show-user", os.environ.get("USER") or getpass.getuser(), "--property=Linger"])
    if rc != 0:
        return None
    return out.strip().lower().endswith("=yes")


def install(
    cfg: dict[str, Any],
    root: Path,
    *,
    runner: Runner = default_runner,
    target_dir: Path | None = None,
    dry_run: bool = False,
    enable_linger: bool = False,
    jobs: tuple[Job, ...] = JOBS,
) -> ActionResult:
    res = ActionResult(ok=False)
    target = target_dir or unit_dir()
    files = render_units(cfg, root, jobs)
    every = {**calendar_specs(cfg), "sync": SYNC_SPEC}
    specs = {j.name: every[j.name] for j in jobs}

    if not (root / "scripts" / "aoc").is_file():
        res.say(f"Cannot find {root / 'scripts' / 'aoc'}. Is this the project folder?")
        return res

    for name, spec in specs.items():
        ok, msg = validate_calendar(spec, runner)
        if ok is False:
            res.say(f"systemd rejected the {name} schedule '{spec}': {msg}. Check schedule settings in config.yaml.")
            return res
        res.say(f"schedule {name:<6} {spec}" + ("" if ok else "   (not checked: systemd-analyze missing)"))

    if dry_run:
        for name, text in files.items():
            res.say(f"\n--- {target / name} ---\n{text.rstrip()}")
        res.say("\nDry run: nothing was written and systemd was not touched.")
        res.ok = True
        return res

    rc, _, err = runner(["systemctl", "--user", "--version"])
    if rc != 0:
        res.say("systemd user services are not available here" + (f" ({err.strip()})" if err.strip() else "") + ".")
        res.say("Log in to a normal desktop or SSH session on Ubuntu and try again.")
        return res

    target.mkdir(parents=True, exist_ok=True)
    # The two modes never run together: that would build and email the paper twice.
    old = [j for j in JOBS + CLOUD_JOBS if j not in jobs and (target / f"aoc-{j.name}.timer").exists()]
    if old:
        runner(["systemctl", "--user", "disable", "--now"] + timer_names(tuple(old)))
        for j in old:
            for suffix in ("service", "timer"):
                (target / f"aoc-{j.name}.{suffix}").unlink(missing_ok=True)
        res.say("switched mode: removed the timers for " + ", ".join(j.name for j in old))
    for name, text in files.items():
        path = target / name
        if path.exists() and path.read_text(encoding="utf-8") == text:
            continue
        path.write_text(text, encoding="utf-8")
        res.changed.append(name)
    res.say(f"unit files in {target}: " + (f"{len(res.changed)} written" if res.changed else "already up to date"))

    rc, out, err = runner(["systemd-analyze", "verify"] + [str(target / n) for n in files])
    if rc not in (0, 127) and (out or err).strip():
        res.say("systemd's own check had comments (not fatal):")
        res.lines += ["  " + ln for ln in (err or out).strip().splitlines()[:6]]

    for cmd in (["systemctl", "--user", "daemon-reload"],
                ["systemctl", "--user", "enable", "--now"] + timer_names(jobs)):
        rc, out, err = runner(cmd)
        if rc != 0:
            res.say(f"Failed: {' '.join(cmd)}\n  {(err or out).strip()}")
            return res
    res.say("timers enabled and started")

    if jobs == CLOUD_JOBS:        # downloading only matters while you are logged in, so linger is not needed
        runner(["systemctl", "--user", "start", "--no-block", "aoc-sync.service"])
        res.say("first download started in the background")
        res.ok = True
        return res

    linger = linger_enabled(runner)
    if linger is False and enable_linger:
        rc, _, err = runner(["loginctl", "enable-linger", os.environ.get("USER") or getpass.getuser()])
        linger = True if rc == 0 else False
        res.say("linger enabled" if rc == 0 else f"could not enable linger: {err.strip()}")
    if linger is False:
        res.say("IMPORTANT: your timers only run while you are logged in. To make them run all the time, even at the "
                "login screen after a reboot, run once:\n  loginctl enable-linger $USER")
    elif linger:
        res.say("linger is on: the schedule runs even when you are logged out")

    runner(["systemctl", "--user", "start", "--no-block", "aoc-tick.service"])
    res.say("first collection started in the background")
    res.ok = True
    return res


def uninstall(*, runner: Runner = default_runner, target_dir: Path | None = None) -> ActionResult:
    res = ActionResult(ok=True)
    target = target_dir or unit_dir()
    runner(["systemctl", "--user", "disable", "--now"] + timer_names(JOBS + CLOUD_JOBS))
    removed = 0
    for job in JOBS + CLOUD_JOBS:
        for suffix in ("service", "timer"):
            p = target / f"aoc-{job.name}.{suffix}"
            if p.exists():
                p.unlink()
                removed += 1
    runner(["systemctl", "--user", "daemon-reload"])
    res.say(f"timers stopped and {removed} unit file(s) removed. Your data and settings were not touched.")
    return res


def _show(runner: Runner, unit: str, props: list[str]) -> dict[str, str]:
    cmd = ["systemctl", "--user", "show", unit] + [f"--property={p}" for p in props]
    rc, out, _ = runner(cmd)
    values: dict[str, str] = {}
    if rc == 0:
        for line in out.splitlines():
            if "=" in line:
                k, _, v = line.partition("=")
                values[k] = v
    return values


def timers_state(runner: Runner = default_runner, jobs: tuple[Job, ...] = JOBS) -> str:
    """'active' (all of them), 'partial', 'inactive' or 'unavailable'."""
    rc, _, _ = runner(["systemctl", "--user", "--version"])
    if rc != 0:
        return "unavailable"
    active, names = 0, timer_names(jobs)
    for t in names:
        rc, out, _ = runner(["systemctl", "--user", "is-active", t])
        if rc == 0 and out.strip() == "active":
            active += 1
    return "active" if active == len(names) else "inactive" if active == 0 else "partial"


def status(runner: Runner = default_runner, jobs: tuple[Job, ...] = JOBS) -> list[dict[str, str]]:
    rows = []
    for job in jobs:
        t = _show(runner, f"aoc-{job.name}.timer",
                  ["UnitFileState", "ActiveState", "NextElapseUSecRealtime", "LastTriggerUSec"])
        s = _show(runner, f"aoc-{job.name}.service", ["Result", "ExecMainStatus", "ExecMainExitTimestamp"])
        rows.append({
            "job": job.name,
            "enabled": t.get("UnitFileState", "not installed") or "not installed",
            "active": t.get("ActiveState", "-"),
            "next": t.get("NextElapseUSecRealtime") or "-",
            "last_trigger": t.get("LastTriggerUSec") or "never",
            "last_result": s.get("Result", "-"),
            "last_exit": s.get("ExecMainStatus", "-"),
        })
    return rows
