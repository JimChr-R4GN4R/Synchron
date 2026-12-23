"""The look of the window: colours, icons, cards, switches and the Export button."""
from __future__ import annotations

import re
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from synchron.config import load_config
from synchron.ui import icons, style, widgets
from synchron.ui.window import MainWindow


@pytest.fixture(autouse=True)
def app(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    ini = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)     # not the user's real settings
    monkeypatch.setattr(widgets, "_settings", ini)
    yield app


def luminance(name: str, dark: bool) -> float:
    c = QColor(style.COLORS[name][dark] if name in style.COLORS else name)
    r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
               for v in (c.redF(), c.greenF(), c.blueF()))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("text, back", [
    ("text", "bg"), ("text", "card"), ("text", "soft"), ("text", "hover"), ("muted", "card"), ("muted", "bg"),
    ("warn", "card"), ("error", "card"), ("white", "accent"), ("white", "#0b7f77"),
    ("video", "wave"), ("dub", "wave"), ("mark", "wave"), ("cross", "wave")])
def test_text_is_readable(text, back, dark):
    a, b = sorted((luminance(text, dark), luminance(back, dark)))
    assert (b + 0.05) / (a + 0.05) >= 4.5       # WCAG AA


def test_the_images_of_the_stylesheet_exist():
    urls = re.findall(r'url\("(.+?)"\)', style.style(False))
    assert urls and all(Path(u).is_file() for u in urls)


@pytest.mark.parametrize("name", icons.ICONS)
def test_every_icon_is_drawn_in_its_colour(name):
    image = icons.pixmap(name, QColor("red"), 36).toImage()
    drawn = [image.pixelColor(x, y) for x in range(36) for y in range(36) if image.pixelColor(x, y).alpha() > 200]
    assert len(drawn) > 20 and all(c.red() > 200 and c.green() < 60 for c in drawn)


def wait_for(condition, seconds: float = 10.0) -> None:
    """Until ``condition()``: a fixed wait is too short when the machine is busy."""
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        QTest.qWait(10)
    assert condition()


def test_a_closed_card_hides_its_body_and_remembers_it():
    page = QWidget()
    lay = QVBoxLayout(page)
    s = widgets.Section("test", "Title")
    s.add(QLabel("one"))
    s.add(QLabel("two"))
    lay.addWidget(s)
    page.show()
    opened = s.sizeHint().height()
    s.set_expanded(False)
    wait_for(lambda: not s.body.isVisible())    # the slide
    assert s.sizeHint().height() == s.header.height() < opened
    assert not widgets.Section("test").header.isChecked()
    s.set_expanded(True)
    wait_for(lambda: s.sizeHint().height() == opened)
    assert s.body.isVisible()


def test_a_card_grows_with_its_content():
    page = QWidget()
    lay = QVBoxLayout(page)
    s = widgets.Section("test", "Title")
    extra = QLabel("more")
    extra.hide()
    s.add(extra)
    lay.addWidget(s)
    lay.addStretch(1)
    page.resize(300, 400)
    page.show()
    before = s.height()
    extra.show()
    wait_for(lambda: s.height() >= before + extra.height() > before)


def test_a_switch_toggles_with_a_click_on_its_text_or_the_keyboard():
    sw = widgets.Switch("Some setting")
    sw.resize(300, 30)
    QTest.mouseClick(sw, Qt.MouseButton.LeftButton, pos=QPoint(5, 15))
    assert sw.isChecked()
    QTest.mouseClick(sw, Qt.MouseButton.LeftButton, pos=QPoint(290, 15))
    assert not sw.isChecked()
    QTest.keyClick(sw, Qt.Key.Key_Space)
    assert sw.isChecked()


def test_the_export_button_shows_the_progress_and_then_its_name():
    w = MainWindow(load_config())
    name = w.export_btn.text()
    w._on_progress(0.42)
    assert "42%" in w.export_btn.text()
    w.export_btn.resize(400, 46)

    def part_is_filled() -> bool:
        image = w.export_btn.grab().toImage()
        return image.pixelColor(image.width() // 10, 5) != image.pixelColor(image.width() * 9 // 10, 5)
    wait_for(part_is_filled)
    w._export_finished()
    assert w.export_btn.text() == name
    w.deleteLater()


def test_the_top_bar_says_when_the_project_has_changes():
    w = MainWindow(load_config())
    clean = w.project_lbl.text()
    w.setWindowModified(True)
    assert w.project_lbl.text().startswith(clean + " · ")
    w.setWindowModified(False)
    assert w.project_lbl.text() == clean
    w.deleteLater()
