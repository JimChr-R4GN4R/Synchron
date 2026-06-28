"""Application entry point."""
from __future__ import annotations

import logging
import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from synchron.config import load_config
from synchron.core.ffmpeg_utils import FFmpegError
from synchron.gui.main_window import MainWindow
from synchron.logging_setup import setup_logging


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Synchron")
    app.setOrganizationName("Synchron")

    config = load_config()
    log_cfg = config.section("logging")
    setup_logging(
        level=log_cfg.get("level", "INFO"),
        console=log_cfg.get("console", True),
        file=log_cfg.get("file", True),
    )
    log = logging.getLogger(__name__)
    log.info("Starting Synchron")

    try:
        window = MainWindow(config)
    except FFmpegError as exc:
        QMessageBox.critical(None, "FFmpeg not found", str(exc))
        return 2

    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
