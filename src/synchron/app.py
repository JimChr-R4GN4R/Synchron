"""Application entry point."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from synchron.config import load_config
from synchron.core.ffmpeg_utils import FFmpegError
from synchron.gui.main_window import MainWindow
from synchron.logging_setup import setup_logging


def _app_icon() -> QIcon:
    """Locate logo.ico / logo.png at runtime (works both from source and PyInstaller bundle)."""
    # PyInstaller unpacks datas next to the exe (sys._MEIPASS); from source: the project root.
    for base in (Path(getattr(sys, "_MEIPASS", "")), Path(__file__).parent.parent.parent):
        icon = QIcon()
        # macOS: only the .png, drawn on Apple's icon grid (the .ico fills its square: too big in the Dock)
        for name in ("logo.png",) if sys.platform == "darwin" else ("logo.ico", "logo.png"):
            if (base / name).exists():
                icon.addFile(str(base / name))
        if not icon.isNull():
            return icon
    return QIcon()


WINDOWS_APP_ID = "JimChr-R4GN4R.Synchron"


def _set_windows_app_id() -> None:
    """Windows: give Synchron its own taskbar identity. Without it the taskbar files the window under
    pythonw.exe and shows Python's icon instead of Synchron's. Must run before the first window is shown."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(WINDOWS_APP_ID)
    except (AttributeError, OSError):   # very old Windows: keep the default grouping
        pass


def main() -> int:
    """Start Synchron. ``--classic`` opens the original single-window interface."""
    _set_windows_app_id()
    if "--classic" not in sys.argv[1:]:
        from synchron.ui.main import main as ui_main
        return ui_main()
    sys.argv = [a for a in sys.argv if a != "--classic"]
    from synchron.i18n import use_english_widgets
    use_english_widgets()
    return _classic_main()


def _start_update_check(window):
    """Classic interface: the same quiet daily check and status-bar notice as the new interface."""
    from synchron.ui.updates import Updates
    window.updates = Updates(window)
    window.updates.check_at_startup()


def _classic_main() -> int:
    app = QApplication(["Synchron", *sys.argv[1:]])     # the name in the macOS menu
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

    _start_update_check(window)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
