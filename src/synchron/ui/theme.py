"""Light / dark theme: follows the system until the user picks one (toolbar button, View → Theme)."""
from __future__ import annotations

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

SETTING = "theme"
SCHEMES = {"system": Qt.ColorScheme.Unknown, "light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark}


class Theme(QObject):
    """The chosen theme. ``changed`` fires when the look changes, by the user or by the system."""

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
        self.choice = choice
        self._settings.setValue(SETTING, choice)
        QApplication.styleHints().setColorScheme(SCHEMES[choice])
        self._later.start(0)

    def toggle(self) -> None:
        self.set("light" if self.dark else "dark")


def tinted(icon: QIcon, color: QColor, size: int = 32) -> QIcon:
    """A one-colour icon in ``color`` (Qt's own play / volume icons are always black)."""
    pm = QPixmap(icon.pixmap(size, size))
    p = QPainter(pm)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    p.fillRect(pm.rect(), color)
    p.end()
    return QIcon(pm)
