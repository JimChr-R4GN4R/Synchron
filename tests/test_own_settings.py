"""The tests don't read or change the settings and the session of the person who runs them (see conftest.py)."""
from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtWidgets import QApplication

from synchron.config import load_config
from synchron.ui import widgets
from synchron.ui.window import MainWindow


def test_the_window_uses_the_settings_and_session_of_the_tests():
    QApplication.instance() or QApplication([])
    w = MainWindow(load_config())
    temp = Path(tempfile.gettempdir()).resolve()
    for used in (w.settings.fileName(), w.updates._settings.fileName(), widgets._settings.fileName(),
                 w._session_file()):
        assert temp in Path(used).resolve().parents
    w.deleteLater()     # not close(): it asks about unsaved changes
