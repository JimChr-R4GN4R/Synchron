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
    """The app icon from logo.ico (16-256 px) AND logo.png (1024 px), so Qt picks a sharp size everywhere
    (the Mac Dock wants 512-1024 px; one small picture alone gets blown up and looks blurry)."""
    # PyInstaller unpacks datas next to the exe (sys._MEIPASS); from source / the packages: the project root.
    for base in (Path(getattr(sys, "_MEIPASS", "")), Path(__file__).parent.parent.parent):
        icon = QIcon()
        for name in ("logo.ico", "logo.png"):
            p = base / name
            if p.exists():
                icon.addFile(str(p))
        if not icon.isNull():
            return icon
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
