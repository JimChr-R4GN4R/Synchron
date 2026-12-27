"""Application logging configuration."""
from __future__ import annotations

import logging
import logging.handlers
import sys
import threading
import traceback
from pathlib import Path

from PySide6.QtCore import QStandardPaths, QSysInfo, qVersion

from synchron import __version__
from synchron.config import AppConfig
from synchron.core.ffmpeg_utils import FFmpegError, ffmpeg_version, resolve_tools

log = logging.getLogger(__name__)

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

    log.debug("Logging initialised (level=%s)", level)


def catch_unexpected_errors(console: bool = True) -> None:
    """Write the errors that nothing caught to the log too, from any thread. The same error from the same place is
    written once: a failing paintEvent comes back many times a second and would push the rest out of the file.
    ``console``: the log is shown there as well, so Python doesn't need to print the error itself."""
    seen: set[tuple] = set()

    def report(kind, error, tb) -> None:
        unexpected = issubclass(kind, Exception)        # not Ctrl+C in a terminal
        if unexpected:
            place = (kind, *((f.filename, f.lineno) for f in traceback.extract_tb(tb)[-1:]))
            if place not in seen:
                seen.add(place)
                log.critical("Unexpected error", exc_info=(kind, error, tb))
        if not (unexpected and console):
            sys.__excepthook__(kind, error, tb)

    sys.excepthook = report
    threading.excepthook = lambda args: report(args.exc_type, args.exc_value, args.exc_traceback)


def _log_ffmpeg(config: AppConfig) -> None:
    try:
        ffmpeg = resolve_tools(config.ffmpeg_path, config.ffprobe_path).ffmpeg
        log.info("%s (%s)", ffmpeg_version(ffmpeg), ffmpeg)
    except (FFmpegError, OSError) as exc:
        log.warning("FFmpeg's version is unknown: %s", exc)


def start_logging(config: AppConfig) -> None:
    """Both interfaces, at the start: the log as the settings want it, with what a bug report needs."""
    cfg = config.section("logging")
    console = bool(cfg.get("console", True))
    setup_logging(level=cfg.get("level", "INFO"), console=console, file=bool(cfg.get("file", True)))
    catch_unexpected_errors(console)
    log.info("Starting Synchron %s on %s (%s, %s), Python %s, Qt %s", __version__, QSysInfo.prettyProductName(),
             QSysInfo.kernelVersion(), QSysInfo.currentCpuArchitecture(), sys.version.split()[0], qVersion())
    # not waited for: a slow disk or an antivirus can hold ffmpeg's first start
    threading.Thread(target=_log_ffmpeg, args=(config,), daemon=True).start()
