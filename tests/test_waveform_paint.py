"""The waveform can be painted before it is loaded, wherever the playhead, the offset and the cuts are."""
from __future__ import annotations

import sys

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from synchron.core.cuts import place_parts
from synchron.gui.waveform_widget import WaveformCanvas

HOUR = 3600.0


@pytest.fixture
def canvas(monkeypatch):
    QApplication.instance() or QApplication([])
    errors: list = []
    monkeypatch.setattr(sys, "excepthook", lambda kind, *_: errors.append(kind))   # errors inside paintEvent
    c = WaveformCanvas()
    c.resize(1200, 200)
    yield c
    c.grab()
    assert not errors


def test_playhead_far_into_a_video_whose_waveform_is_not_loaded(canvas):
    canvas.set_playhead(HOUR)


@pytest.mark.parametrize("offset", [HOUR * 1000, -HOUR * 1000])
def test_big_offset_without_a_waveform(canvas, offset):
    canvas.set_offset(offset)


def test_cuts_without_a_waveform(canvas):
    canvas.set_parts(place_parts([{"src": HOUR, "gap_ms": 0}], 1.0, 2 * HOUR))


def test_the_playhead_is_drawn_only_in_view(canvas):
    canvas.set_video_waveform(np.zeros(100, dtype=np.float32), 100.0)
    canvas.set_playhead(50.0)
    assert canvas._visible_x(50.0) == 600
    color = canvas.grab().toImage().pixelColor(600, 40)
    assert min(color.red(), color.green(), color.blue()) > 200
    assert canvas._visible_x(-1.0) is None and canvas._visible_x(101.0) is None
