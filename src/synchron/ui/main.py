"""Start the Synchron interface (the classic one is ``synchron --classic``)."""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication


def main() -> int:
    from synchron.app import _app_icon
    from synchron.config import load_config
    from synchron.logging_setup import start_logging

    app = QApplication(["Synchron", *sys.argv[1:]])     # macOS shows this name in the menu: About / Quit Synchron
    app.setApplicationName("Synchron")
    app.setOrganizationName("Synchron")
    app.setApplicationDisplayName("Synchron")
    app.setWindowIcon(_app_icon())

    config = load_config()
    start_logging(config)

    from synchron.ui.window import MainWindow
    win = MainWindow(config)
    win.show()

    project = next((a for a in sys.argv[1:] if a.endswith(".synchronproj") and os.path.exists(a)), None)

    def begin() -> None:
        if project:
            win.open_project(project, ask=False)
        else:
            win.offer_resume()
        win.tour_after_update()             # after the question of offer_resume, not over it

    QTimer.singleShot(150 if project else 250, begin)

    win.updates.check_at_startup()      # quiet, at most once a day (Help menu: check now / turn off)
    return app.exec()
