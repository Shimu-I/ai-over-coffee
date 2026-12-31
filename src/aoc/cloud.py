"""Cloud mode: GitHub Actions builds the paper every morning (.github/workflows/daily.yml), and this
machine only downloads the finished PDFs, whenever it is on and online.

Everything goes through the `gh` command, which already holds your GitHub login, so no new password or
token is stored. All commands go through an injectable `runner`, so this is tested without a network.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, time as dtime, timedelta, timezone
from pathlib import Path
from typing import Any

from .editorial.pipeline import get_tz, validate_pdf
from .names import day_of
from .scheduler import Runner, default_runner

WORKFLOW = "daily.yml"
_NAME = re.compile(r"edition-(\d{4}-\d{2}-\d{2})")
# Only artifacts made by this repository's own default branch: a pull request from a stranger's fork
# can also upload artifacts, and those must never end up in your folder.
_JQ = ('.artifacts[] | select(.expired == false and (.name | startswith("edition-")) '
       'and .workflow_run.head_repository_id == .workflow_run.repository_id '
       'and (.workflow_run.head_branch == "master" or .workflow_run.head_branch == "main")) '
       '| [.name, .workflow_run.id] | @tsv')


@dataclass
class SyncResult:
    ok: bool = True
    saved: list[Path] = field(default_factory=list)
    message: str = ""


def folder(cfg: dict[str, Any], root: Path) -> Path:
    p = Path(os.path.expanduser(str(cfg["cloud"]["folder"])))
    return p if p.is_absolute() else root / p


def find_repo(cfg: dict[str, Any], root: Path, runner: Runner = default_runner) -> str | None:
    if cfg["cloud"]["repo"]:
        return str(cfg["cloud"]["repo"])
    rc, out, _ = runner(["git", "-C", str(root), "remote", "get-url", "origin"])
    m = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", out.strip()) if rc == 0 else None
    return m.group(1) if m else None


def rescue(cfg: dict[str, Any], repo: str, have_today: bool, runner: Runner, now: datetime) -> str:
    """GitHub sometimes skips a scheduled start without a word. If today's paper is overdue and no run was even
    started today, start one. A run that started and failed emails its own error, so it is left alone."""
    local = now.astimezone(get_tz(cfg))
    h, m = (int(x) for x in str(cfg["cloud"]["start_missed_after"]).split(":"))
    if have_today or local.time() < dtime(h, m):
        return ""
    midnight = datetime.combine(local.date(), dtime(0, 0), tzinfo=local.tzinfo).astimezone(timezone.utc)
    rc, out, _ = runner(["gh", "api", f"repos/{repo}/actions/workflows/{WORKFLOW}/runs?per_page=1&created=>={midnight:%Y-%m-%dT%H:%M:%SZ}",
                         "--jq", ".total_count"])
    if rc != 0 or out.strip() != "0":
        return ""
    rc, _, err = runner(["gh", "workflow", "run", WORKFLOW, "-R", repo])
    return ("GitHub had not started today's paper, so it was started now" if rc == 0
            else f"GitHub has not started today's paper, and starting it failed ({err.strip()[:120]})")


def sync(cfg: dict[str, Any], root: Path, runner: Runner = default_runner, now: datetime | None = None) -> SyncResult:
    """Download every edition that is not in the folder yet."""
    repo = find_repo(cfg, root, runner)
    if not repo:
        return SyncResult(False, message="No GitHub repository found. Set cloud.repo in config/config.yaml (owner/name).")
    rc, out, err = runner(["gh", "api", "--paginate", f"repos/{repo}/actions/artifacts?per_page=100", "--jq", _JQ])
    if rc != 0:
        return SyncResult(False, message=f"Could not reach GitHub ({(err or out).strip()[:160]}). It will try again next time.")
    runs: dict[str, int] = {}
    for line in out.splitlines():
        name, _, run = line.partition("\t")
        m = _NAME.fullmatch(name)
        if m and run.isdigit():
            runs[m.group(1)] = max(int(run), runs.get(m.group(1), 0))     # the newest build of a day wins
    dest = folder(cfg, root)
    dest.mkdir(parents=True, exist_ok=True)
    res = SyncResult()
    problems = []
    have = {day_of(p.name) for p in dest.glob("*.pdf")}
    for day, run in sorted(runs.items()):
        if day in have:
            continue
        with tempfile.TemporaryDirectory(dir=dest, prefix=".sync-") as tmp:
            rc, _, err = runner(["gh", "run", "download", str(run), "-R", repo, "-n", f"edition-{day}", "-D", tmp])
            pdf = next((p for p in Path(tmp).glob("*.pdf") if day_of(p.name) == day), Path(tmp) / "missing.pdf")
            bad = [err.strip()[:120] or "download failed"] if rc != 0 else validate_pdf(pdf)
            if bad:
                problems.append(f"{day}: {'; '.join(bad)}")
                continue
            final = dest / pdf.name
            os.replace(pdf, final)            # only complete, checked files ever appear in the folder
            res.saved.append(final)
    now = now or datetime.now(timezone.utc)
    late = rescue(cfg, repo, now.astimezone(get_tz(cfg)).date().isoformat() in runs, runner, now)
    count = sum(day_of(p.name) is not None for p in dest.glob("*.pdf"))
    res.ok = not problems
    res.message = (f"{len(res.saved)} new edition(s) saved; {count} in {dest}"
                   + (". Problems: " + " | ".join(problems) if problems else "")
                   + (f". {late}" if late else ""))
    return res


def check(cfg: dict[str, Any], root: Path, runner: Runner = default_runner, now: datetime | None = None) -> list[str]:
    """What needs attention in cloud mode; an empty list means all is well."""
    now = now or datetime.now(timezone.utc)
    repo = find_repo(cfg, root, runner)
    if not repo:
        return ["No GitHub repository found for this project."]
    rc, out, err = runner(["gh", "api", f"repos/{repo}/actions/workflows/{WORKFLOW}"])
    if rc != 0:
        return [f"Could not ask GitHub about the daily run: {(err or out).strip()[:160]}"]
    problems = []
    try:
        state = json.loads(out).get("state", "unknown")
    except ValueError:
        state = "unknown"
    if state != "active":
        problems.append(f"GitHub has switched the daily run off ({state}). Turn it back on: gh workflow enable {WORKFLOW} -R {repo}")
    days = sorted(filter(None, (day_of(p.name) for p in folder(cfg, root).glob("*.pdf"))))
    limit = (now.astimezone(get_tz(cfg)) - timedelta(days=1)).date().isoformat()
    if not days or days[-1] < limit:
        problems.append(f"The newest edition here is {days[-1] if days else 'missing'}. Run: scripts/aoc sync")
    return problems
