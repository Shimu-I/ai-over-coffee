"""File logging with rotation, so a month of unattended runs never fills the disk."""

from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path
from typing import Any

from .config import load_config

_MARK = "_aoc_handler"
FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def setup_logging(root: Path, cfg: dict[str, Any] | None = None, level: int = logging.INFO) -> Path:
    """Send everything under the 'aoc' logger to logs/aoc.log (1 MB x 5 files). Safe to call twice."""
    cfg = cfg or load_config(root)
    logs = Path(cfg["paths"]["logs_dir"])
    logs = logs if logs.is_absolute() else root / logs
    logs.mkdir(parents=True, exist_ok=True)
    path = logs / "aoc.log"
    logger = logging.getLogger("aoc")
    logger.setLevel(level)
    for h in list(logger.handlers):
        if getattr(h, _MARK, False):
            logger.removeHandler(h)
            h.close()
    handler = logging.handlers.RotatingFileHandler(path, maxBytes=1_000_000, backupCount=5, encoding="utf-8")
    handler.setFormatter(logging.Formatter(FORMAT))
    setattr(handler, _MARK, True)
    logger.addHandler(handler)
    return path
