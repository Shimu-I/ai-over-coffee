"""Shared test helpers."""

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def make_root(tmp: Path) -> Path:
    """A throwaway project folder holding a copy of the real config."""
    shutil.copytree(ROOT / "config", tmp / "config")
    return tmp
