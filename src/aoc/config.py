"""Configuration: defaults in code, overridden by config.yaml, then config.local.yaml."""

from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import Any

import yaml

VALID_KINDS = {"company", "research", "industry"}

DEFAULTS: dict[str, Any] = {
    "publication": {"name": "AI Over Coffee", "tagline": "The AI world, one morning at a time"},
    "schedule": {
        "timezone": "Asia/Dhaka",
        "collect_every_minutes": 60,
        "edition_time": "06:30",
        "health_check_time": "08:00",
    },
    "paths": {
        "data_dir": "data",
        "logs_dir": "logs",
        "output_dir": "output",
        "database": "data/aoc.db",
    },
    "retention": {"keep_pdfs_days": 90, "keep_article_text_days": 60, "keep_logs_days": 30},
    "health": {
        "source_failure_alert_after": 3,   # consecutive failed fetches before a source is flagged
        "collect_stale_hours": None,       # alert if no successful collection for this long (None = 3x the interval)
        "edition_grace_minutes": 90,       # alert if today's edition is still missing this long after edition_time
        "gap_hours": 6,                    # report a pause in collection longer than this
        "quiet_source_days": 14,           # flag a feed that answers but has had nothing new for this long
        "disk_alert_mb": 500,
        "disk_warn_mb": 2000,
        "alert_repeat_hours": 24,          # the same alert is not emailed again within this time
    },
    "collect": {
        "workers": 8,
        "timeout_seconds": 12,
        "retries": 1,
        "max_items_per_feed": 150,
        "max_age_days": 14,
    },
    "edition": {
        "lookback_hours": 48,
        "headlines_max": 5,
        "headlines_min_score": 5.0,
        "research_max": 5,
        "also_max": 8,
        "summary_chars": 420,
    },
    "cloud": {
        "repo": None,                                 # owner/name; None = read it from the git remote
        "folder": "papers",                           # where `aoc sync` keeps the PDFs, inside the project
        "start_missed_after": "07:30",                # `aoc sync` starts today's paper if GitHub has not by then
    },
    "email": {
        "subject_prefix": "AI Over Coffee",
        "retries": 3,
        "retry_delays_seconds": [10, 30],
        "retry_unsent_within_days": 3,
    },
    "reminders": [],                                  # notes shown at the top of the email on given days
}


def project_root() -> Path:
    """Project root: $AOC_HOME if set, else two levels above this file's package."""
    env = os.environ.get("AOC_HOME")
    if env:
        return Path(env).expanduser().resolve()
    return Path(__file__).resolve().parents[2]


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _load_yaml(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a YAML mapping at the top level")
    return data


def load_config(root: Path | None = None) -> dict[str, Any]:
    root = root or project_root()
    cfg = copy.deepcopy(DEFAULTS)
    for name in ("config.yaml", "config.local.yaml"):
        path = root / "config" / name
        if path.exists():
            cfg = deep_merge(cfg, _load_yaml(path))
    return cfg


def validate_sources(sources: list[dict[str, Any]]) -> None:
    seen: set[str] = set()
    for src in sources:
        sid = src.get("id")
        if not sid or not isinstance(sid, str):
            raise ValueError(f"source without a valid id: {src!r}")
        if sid in seen:
            raise ValueError(f"duplicate source id: {sid}")
        seen.add(sid)
        if not src.get("name"):
            raise ValueError(f"source {sid}: missing name")
        if src.get("kind") not in VALID_KINDS:
            raise ValueError(f"source {sid}: kind must be one of {sorted(VALID_KINDS)}")
        rel = src.get("reliability", 3)
        if not isinstance(rel, int) or not 1 <= rel <= 5:
            raise ValueError(f"source {sid}: reliability must be an integer 1..5")
        for field in ("feed_url", "homepage"):
            url = src.get(field)
            if url is not None and not str(url).startswith(("http://", "https://")):
                raise ValueError(f"source {sid}: {field} must be an http(s) URL or null")


def load_sources(root: Path | None = None) -> list[dict[str, Any]]:
    root = root or project_root()
    data = _load_yaml(root / "config" / "sources.yaml")
    sources = data.get("sources")
    if not isinstance(sources, list):
        raise ValueError("config/sources.yaml must contain a 'sources' list")
    validate_sources(sources)
    return sources


def db_path(cfg: dict[str, Any] | None = None, root: Path | None = None) -> Path:
    root = root or project_root()
    cfg = cfg or load_config(root)
    rel = cfg.get("paths", {}).get("database", "data/aoc.db")
    p = Path(rel)
    return p if p.is_absolute() else root / p


def output_dir(cfg: dict[str, Any] | None = None, root: Path | None = None) -> Path:
    root = root or project_root()
    cfg = cfg or load_config(root)
    p = Path(cfg.get("paths", {}).get("output_dir", "output"))
    return p if p.is_absolute() else root / p


# ---- secrets from a private env file (no extra dependency) -------------------------


def parse_env_text(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def config_dir_env_path() -> Path:
    return Path.home() / ".config" / "ai-over-coffee" / "env"


def perms_supported(directory: Path) -> bool:
    """Can this folder keep a file private? (Not true on NTFS/exFAT/FAT mounts.)"""
    import tempfile
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=directory, delete=True) as tmp:
            os.chmod(tmp.name, 0o600)
            return (os.stat(tmp.name).st_mode & 0o077) == 0
    except OSError:
        return False


def env_file(root: Path | None = None) -> Path:
    """Where secrets live. Order: $AOC_ENV_FILE, ~/.config/ai-over-coffee/env, <project>/.env.
    If none exists yet, the place a new one should be created: the project folder when it can
    keep files private, otherwise ~/.config (e.g. when the project sits on a mounted NTFS drive)."""
    explicit = os.environ.get("AOC_ENV_FILE")
    if explicit:
        return Path(explicit).expanduser()
    root = root or project_root()
    for cand in (config_dir_env_path(), root / ".env"):
        if cand.exists():
            return cand
    return root / ".env" if perms_supported(root) else config_dir_env_path()


def load_env(root: Path | None = None) -> dict[str, str]:
    """Read the secrets file into os.environ without overriding variables already set.
    Returns the values found in the file."""
    path = env_file(root)
    if not path.exists():
        return {}
    values = parse_env_text(path.read_text(encoding="utf-8"))
    for key, val in values.items():
        os.environ.setdefault(key, val)
    return values


def env_file_is_private(root: Path | None = None) -> bool | None:
    """True if the secrets file is readable only by you; None if it does not exist."""
    path = env_file(root)
    if not path.exists():
        return None
    return (path.stat().st_mode & 0o077) == 0
