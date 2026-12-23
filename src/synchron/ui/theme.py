"""Light / dark theme: follows the system until the user picks one (toolbar button, View → Theme)."""
from __future__ import annotations

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication

SETTING = "theme"
SCHEMES = {"system": Qt.ColorScheme.Unknown, "light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark}


class Theme(QObject):
    """The chosen theme. ``changed`` fires when the look changes, by the user or by the system."""

    aboutToChange = Signal()     # the user picked a theme: the window still has its old colours
    changed = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self._settings = settings
        saved = settings.value(SETTING)
        self.choice = saved if saved in SCHEMES else "system"
        hints = QApplication.styleHints()
        hints.setColorScheme(SCHEMES[self.choice])
        # Qt gives the widgets their new palette after this signal: restyle them once that is done
        self._later = QTimer(self)
        self._later.setSingleShot(True)
        self._later.timeout.connect(self.changed)
        hints.colorSchemeChanged.connect(lambda _: self._later.start(0))

    @property
    def dark(self) -> bool:
        if self.choice == "system":
            return QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
        return self.choice == "dark"

    def set(self, choice: str) -> None:
        self.aboutToChange.emit()
        self.choice = choice
        self._settings.setValue(SETTING, choice)
        QApplication.styleHints().setColorScheme(SCHEMES[choice])
        self._later.start(0)

    def toggle(self) -> None:
        self.set("light" if self.dark else "dark")
