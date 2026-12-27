"""While the video plays, only the place of the playhead is drawn again, and it looks as if everything was."""
from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtCore import QPoint
from PySide6.QtGui import QImage, QRegion
from PySide6.QtWidgets import QApplication

from synchron.core.cuts import place_parts
from synchron.gui.hdwave import HD
from synchron.gui.waveform_widget import WaveformCanvas


@pytest.mark.parametrize("cuts", [[], [{"src": 20.0, "gap_ms": 4000.0}, {"src": 40.0, "gap_ms": -3000.0}]])
def test_only_the_line_is_drawn_again(monkeypatch, cuts):
    app = QApplication.instance() or QApplication([])
    drawn, paint = [], WaveformCanvas.paintEvent
    monkeypatch.setattr(WaveformCanvas, "paintEvent", lambda self, e: drawn.append(e.region()) or paint(self, e))
    canvas = WaveformCanvas()
    canvas.resize(600, 200)
    hd = HD((np.random.default_rng(1).normal(0, 6000, 60 * 8000)).astype(np.int16), 8000)
    for lane, show in (("video", canvas.set_video_waveform), ("dub", canvas.set_dub_waveform)):
        canvas.set_detail(lane, hd)
        show(hd.api_peaks(2000), hd.dur)
    canvas.set_parts(place_parts(cuts, 1.0, hd.dur))
    canvas.show()
    app.processEvents()
    screen = canvas.screen()
    drawn.clear()
    for second in (10.0, 10.001, 21.0, 38.5):
        canvas.set_playhead(second)
        app.processEvents()
    assert len(drawn) == 3 and all(sum(r.width() for r in region) <= 6 for region in drawn)     # 10.001: same pixel
    seen = screen.grabWindow(canvas.winId()).toImage()
    canvas.update()
    app.processEvents()
    assert seen == screen.grabWindow(canvas.winId()).toImage()
    canvas.hide()


@pytest.mark.parametrize("scale", [1.0, 1.25, 1.5, 1.75])
def test_no_stripes_and_nothing_left_behind_on_a_scaled_screen(scale):
    QApplication.instance() or QApplication([])
    canvas = WaveformCanvas()
    canvas.resize(600, 200)
    loud = HD((np.sin(np.arange(60 * 8000) * 0.9) * 22000).astype(np.int16), 8000)
    canvas.set_detail("video", loud)
    canvas.set_video_waveform(loud.api_peaks(2000), loud.dur)

    def draw(image: QImage, first: int, width: int) -> np.ndarray:
        canvas.render(image, QPoint(first, 0), QRegion(first, 0, width, 200))
        return np.frombuffer(image.constBits(), np.uint32).reshape(image.height(), -1).copy()
    image = QImage(int(600 * scale), int(200 * scale), QImage.Format.Format_RGB32)
    image.setDevicePixelRatio(scale)
    whole = draw(image, 0, 600)
    assert len(np.unique(whole[int(70 * scale), 20:-20])) == 1          # as loud everywhere: one colour
    for x in range(100, 140):
        assert (draw(image, x, 3) == whole).all()
