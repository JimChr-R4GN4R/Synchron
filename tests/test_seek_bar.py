"""A click on the preview's time bar goes there, and the bar can still be dragged."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from synchron.gui.player_widget import PreviewPlayer

LEFT = Qt.MouseButton.LeftButton


@pytest.fixture
def bar(monkeypatch):
    QApplication.instance() or QApplication([])
    seeks: list[int] = []
    monkeypatch.setattr(PreviewPlayer, "seek_ms", lambda self, ms: seeks.append(ms))
    p = PreviewPlayer()
    p.resize(800, 300)
    p.show()
    s = p._seek_slider
    s.setRange(0, 100_000)
    yield s, seeks
    p.hide()


@pytest.mark.parametrize("part", [0.25, 0.5, 0.9])
def test_click_goes_there(bar, part):
    s, seeks = bar
    QTest.mouseClick(s, LEFT, pos=QPoint(int(s.width() * part), s.height() // 2))
    assert len(seeks) == 1 and abs(seeks[0] - part * 100_000) < 3000
    assert s.value() == seeks[0] and not s.isSliderDown()


def test_ends_are_reachable(bar):
    s, seeks = bar
    QTest.mouseClick(s, LEFT, pos=QPoint(s.width() - 1, s.height() // 2))
    QTest.mouseClick(s, LEFT, pos=QPoint(0, s.height() // 2))
    assert seeks == [100_000, 0]


def test_press_and_drag(bar):
    s, seeks = bar
    y = s.height() // 2
    QTest.mousePress(s, LEFT, pos=QPoint(s.width() // 4, y))
    assert s.isSliderDown()                 # playback must not move the handle meanwhile
    QTest.mouseMove(s, QPoint(s.width() * 3 // 4, y))
    QTest.mouseRelease(s, LEFT, pos=QPoint(s.width() * 3 // 4, y))
    assert abs(seeks[0] - 25_000) < 3000 and abs(seeks[-1] - 75_000) < 3000
