"""Start the Synchron interface (the classic one is ``synchron --classic``)."""
from __future__ import annotations

import logging
import os
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication


def main() -> int:
    from synchron.app import _app_icon, _start_update_check
    from synchron.config import load_config
    from synchron.logging_setup import setup_logging

    app = QApplication(sys.argv)
    app.setApplicationName("Synchron")
    app.setOrganizationName("Synchron")
    app.setApplicationDisplayName("Synchron")
    app.setWindowIcon(_app_icon())

    config = load_config()
    log_cfg = config.section("logging") or {}
    setup_logging(level=log_cfg.get("level", "INFO"), console=bool(log_cfg.get("console", True)),
                  file=bool(log_cfg.get("file", True)))
    logging.getLogger(__name__).info("Starting Synchron")

    from synchron.ui.window import MainWindow
    win = MainWindow(config)
    win.show()

    project = next((a for a in sys.argv[1:] if a.endswith(".synchronproj") and os.path.exists(a)), None)
    if project:
        QTimer.singleShot(150, lambda: win.open_project(project, ask=False))
    else:
        QTimer.singleShot(250, win.offer_resume)

    checker = _start_update_check(win)  # keep a reference while the app runs
    code = app.exec()
    del checker
    return code
