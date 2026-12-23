"""Light / dark theme: follows the system by default, the button switches it, the choice is remembered."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import QApplication

from synchron.config import load_config
from synchron.ui import widgets
from synchron.ui.theme import Theme, tinted
from synchron.ui.window import MainWindow


@pytest.fixture
def settings(tmp_path):
    QApplication.instance() or QApplication([])
    yield QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    QApplication.styleHints().setColorScheme(Qt.ColorScheme.Unknown)


def test_follows_the_system_until_a_theme_is_chosen(settings):
    t = Theme(settings)
    assert t.choice == "system"
    assert t.dark == (QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark)


def test_toggle_switches_and_is_remembered(settings):
    t = Theme(settings)
    was = t.dark
    t.toggle()
    assert t.dark is not was and Theme(settings).choice == t.choice == ("light" if was else "dark")
    t.toggle()
    assert t.dark is was


def test_unknown_saved_value_means_system(settings):
    settings.setValue("theme", "purple")
    assert Theme(settings).choice == "system"


def test_every_colour_is_filled_in():
    light, dark = widgets.style(False), widgets.style(True)
    assert "@" not in light + dark and light != dark


def test_tinted_icon_takes_the_colour(settings):
    pm = QPixmap(32, 32)
    pm.fill(QColor("black"))
    assert tinted(QIcon(pm), QColor("white")).pixmap(32, 32).toImage().pixelColor(16, 16) == QColor("white")


def test_window_button_restyles_the_window(settings):
    w = MainWindow(load_config())
    w.theme._settings = settings            # not the user's real settings
    for choice in ("dark", "light"):
        w.theme.set(choice)
        QApplication.processEvents()
        assert w.styleSheet() == widgets.style(choice == "dark")
        assert [c for c, a in w._theme_actions.items() if a.isChecked()] == [choice]
    w.theme_btn.click()
    assert w.theme.dark
    w.deleteLater()     # not close(): closeEvent saves to the user's real settings
