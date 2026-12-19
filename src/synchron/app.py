"""Application entry point."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from synchron.config import load_config
from synchron.core.ffmpeg_utils import FFmpegError
from synchron.gui.main_window import MainWindow
from synchron.logging_setup import setup_logging
from synchron.updater import CURRENT_VERSION, DOWNLOAD_URL, UpdateChecker


def _app_icon() -> QIcon:
    """Locate logo.ico / logo.png at runtime (works both from source and PyInstaller bundle)."""
    # PyInstaller unpacks datas next to the exe; sys._MEIPASS is the temp dir.
    base = Path(getattr(sys, "_MEIPASS", ""))
    for name in ("logo.ico", "logo.png"):
        p = base / name
        if p.exists():
            return QIcon(str(p))
    # Running from source tree: look relative to this file's package root.
    for name in ("logo.ico", "logo.png"):
        p = Path(__file__).parent.parent.parent / name
        if p.exists():
            return QIcon(str(p))
    return QIcon()


def main() -> int:
    """Start Synchron. ``--classic`` opens the original single-window interface."""
    if "--classic" not in sys.argv[1:]:
        from synchron.ui.main import main as ui_main
        return ui_main()
    sys.argv = [a for a in sys.argv if a != "--classic"]
    from synchron.i18n import use_english_widgets
    use_english_widgets()
    return _classic_main()


def _start_update_check(window) -> UpdateChecker:
    """Background update check — doesn't block startup. Keep the returned object alive."""
    checker = UpdateChecker()
    checker.update_available.connect(lambda v: _on_update(v, window))
    checker.start()
    return checker


def _classic_main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Synchron")
    app.setOrganizationName("Synchron")
    icon = _app_icon()
    app.setWindowIcon(icon)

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

    _checker = _start_update_check(window)  # noqa: F841 (kept alive while the app runs)

    return app.exec()


def _on_update(remote_version: str, parent) -> None:
    reply = QMessageBox.question(
        parent,
        "Update available",
        f"A new version of Synchron is available: <b>v{remote_version}</b><br>"
        f"(you have v{CURRENT_VERSION})<br><br>"
        f"Open the download page?",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
    )
    if reply == QMessageBox.StandardButton.Yes:
        QDesktopServices.openUrl(QUrl(DOWNLOAD_URL))


if __name__ == "__main__":
    raise SystemExit(main())
