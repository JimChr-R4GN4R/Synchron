"""The tests have settings and a session file of their own, never those of the person who runs them."""
from __future__ import annotations

import tempfile
from pathlib import Path

import pytest
from PySide6 import QtCore

_folder = tempfile.TemporaryDirectory(prefix="synchron-tests-", ignore_cleanup_errors=True)
OWN = Path(_folder.name)


class _Settings(QtCore.QSettings):
    """The app's settings in a file under ``OWN`` (on Windows they are in the registry, which can't be moved)."""

    def __init__(self, *args) -> None:
        if args == ("Synchron", "Synchron"):
            args = (str(OWN / "settings.ini"), QtCore.QSettings.Format.IniFormat)
        super().__init__(*args)


# before anything of synchron is imported: its modules take QSettings from here, and i18n reads the language at once
QtCore.QSettings = _Settings
_Settings("Synchron", "Synchron").setValue("language", "en")

from synchron.ui import window  # noqa: E402

window.app_data_dir = lambda: OWN       # for good: a window of an earlier test may still save its session


@pytest.fixture(autouse=True)
def _nothing_saved_yet():
    """What a test saved is not there for the next one."""
    _Settings("Synchron", "Synchron").clear()
    for session in OWN.glob("session.*"):
        session.unlink()
