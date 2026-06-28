"""Application logging configuration."""
from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path

from PySide6.QtCore import QStandardPaths

_FMT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"


def log_dir() -> Path:
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    path = Path(base or Path.home() / ".synchron") / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def setup_logging(level: str = "INFO", console: bool = True, file: bool = True) -> None:
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    root.handlers.clear()
    fmt = logging.Formatter(_FMT)

    if console:
        ch = logging.StreamHandler()
        ch.setFormatter(fmt)
        root.addHandler(ch)

    if file:
        fh = logging.handlers.RotatingFileHandler(
            log_dir() / "synchron.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        fh.setFormatter(fmt)
        root.addHandler(fh)

    logging.getLogger(__name__).debug("Logging initialised (level=%s)", level)
