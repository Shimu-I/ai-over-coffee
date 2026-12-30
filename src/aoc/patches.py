"""Patch ledger: which patches exist, and which are applied, committed and pushed.

Everything is read from the project itself (PATCH_LEVEL, PATCH_LOG, docs/patches
and git), so it shows what is true on this machine rather than what anyone remembers.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

_SUBJECT_RE = re.compile(r"\(patch (\d{3})\)")


@dataclass
class PatchRow:
    id: str
    title: str
    applied_on: str | None
    commit: str | None       # short hash, or None if not committed / no repo
    pushed_to: str | None    # e.g. "origin/master", "no", "no remote", or None without a repo


def _git(root: Path, *args: str) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), *args], capture_output=True, text=True, timeout=20
        )
    except (OSError, subprocess.SubprocessError):
        return 127, ""
    return proc.returncode, proc.stdout


def current_level(root: Path) -> int:
    f = root / "PATCH_LEVEL"
    try:
        return int(f.read_text().strip() or 0)
    except (OSError, ValueError):
        return 0


def read_patch_log(root: Path) -> dict[str, tuple[str, str]]:
    out: dict[str, tuple[str, str]] = {}
    f = root / "PATCH_LOG"
    if not f.exists():
        return out
    for line in f.read_text(encoding="utf-8").splitlines():
        parts = line.split(None, 2)
        if len(parts) >= 3 and parts[0].isdigit():
            out[parts[0]] = (parts[1], parts[2])
    return out


def read_doc_titles(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    folder = root / "docs" / "patches"
    if not folder.is_dir():
        return out
    for p in sorted(folder.glob("[0-9][0-9][0-9]-*.md")):
        first = p.read_text(encoding="utf-8").splitlines()[:1]
        m = re.match(r"#\s*Patch\s+\d+\s*-\s*(.+)", first[0]) if first else None
        out[p.name[:3]] = m.group(1).strip() if m else p.stem[4:].replace("-", " ")
    return out


def collect(root: Path) -> tuple[list[PatchRow], dict[str, str]]:
    log = read_patch_log(root)
    docs = read_doc_titles(root)
    ids = sorted(set(log) | set(docs))

    rc, inside = _git(root, "rev-parse", "--is-inside-work-tree")
    has_repo = rc == 0 and inside.strip() == "true"
    info = {"repo": "yes" if has_repo else "no", "branch": "", "remote": ""}
    commits: dict[str, str] = {}
    has_remote = False
    if has_repo:
        info["branch"] = _git(root, "branch", "--show-current")[1].strip()
        rc, url = _git(root, "remote", "get-url", "origin")
        info["remote"] = url.strip() if rc == 0 else ""
        has_remote = bool(_git(root, "remote")[1].strip())
        rc, log_out = _git(root, "log", "--all", "--format=%h%x09%s")
        for line in log_out.splitlines():  # newest first: keep the newest commit per patch
            h, _, subject = line.partition("\t")
            m = _SUBJECT_RE.search(subject)
            if m and m.group(1) not in commits:
                commits[m.group(1)] = h

    rows: list[PatchRow] = []
    for pid in ids:
        applied = log.get(pid, (None, ""))[0]
        title = log.get(pid, (None, docs.get(pid, "")))[1] or docs.get(pid, "")
        commit = commits.get(pid) if has_repo else None
        pushed: str | None = None
        if has_repo and commit:
            if not has_remote:
                pushed = "no remote"
            else:
                _, branches = _git(root, "branch", "-r", "--contains", commit)
                names = [b.strip() for b in branches.splitlines() if b.strip() and "->" not in b]
                pushed = f"yes ({names[0]})" if names else "no"
        rows.append(PatchRow(pid, title, applied, commit, pushed))
    return rows, info


def render_markdown(rows: list[PatchRow], level: int, info: dict[str, str], now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    lines = [
        "# Patch ledger",
        "",
        f"Generated {now.strftime('%Y-%m-%d %H:%M UTC')}. Refresh with `scripts/aoc patches --write`.",
        "This file is git-ignored on purpose: it describes this machine, not the repository.",
        "",
        f"Project level: **{level:03d}**"
        + (f" - branch `{info['branch']}`" if info.get("branch") else "")
        + (f" - remote {info['remote']}" if info.get("remote") else ""),
        "",
        "| Patch | Title | Applied | Committed | Pushed |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        applied = r.applied_on or ("not applied" if int(r.id) > level else "yes")
        committed = r.commit or ("no repo" if info.get("repo") == "no" else "no")
        pushed = r.pushed_to or "-"
        lines.append(f"| {r.id} | {r.title} | {applied} | {committed} | {pushed} |")
    lines += [
        "",
        "Which zips Claude has *given* you is tracked in the chat: paste your terminal output",
        "there and Claude confirms where each patch stands.",
        "",
    ]
    return "\n".join(lines)


def render_text(rows: list[PatchRow], level: int, info: dict[str, str]) -> str:
    out = [f"Project level {level:03d}"
           + (f"  branch {info['branch']}" if info.get("branch") else "")
           + (f"  remote {info['remote']}" if info.get("remote") else ""), ""]
    out.append(f"{'patch':<6}{'applied':<14}{'committed':<12}{'pushed':<22}title")
    for r in rows:
        applied = r.applied_on or ("not applied" if int(r.id) > level else "yes")
        committed = r.commit or ("no repo" if info.get("repo") == "no" else "no")
        out.append(f"{r.id:<6}{applied:<14}{committed:<12}{(r.pushed_to or '-'):<22}{r.title}")
    return "\n".join(out)


def write_ledger(root: Path) -> Path:
    rows, info = collect(root)
    path = root / ".patch-history" / "LEDGER.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_markdown(rows, current_level(root), info), encoding="utf-8")
    return path
