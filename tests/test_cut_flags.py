"""Every cut has a flag on the dub waveform; hovering its row in the cut list turns the flag green."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QEvent, QPointF
from PySide6.QtGui import QEnterEvent
from PySide6.QtWidgets import QApplication

from synchron.config import load_config
from synchron.gui.waveform_widget import WaveformCanvas
from synchron.ui.window import MainWindow


def flag_color(canvas, sec):
    img = canvas.grab().toImage()
    x, y = int(canvas._sec_to_x(sec)), int(canvas.height() * 0.6)
    c = img.pixelColor(x, y)
    return c.red(), c.green()


def test_flags_and_the_hovered_one():
    QApplication.instance() or QApplication([])
    c = WaveformCanvas()
    c.resize(800, 200)
    c.set_dub_waveform(np.zeros(100, dtype=np.float32), 10.0)
    c.set_cut_flags([2.0, 6.0])
    r, g = flag_color(c, 6.0)
    assert r > 200 and g < 100                      # red
    c.set_active_cut(1)
    r, g = flag_color(c, 6.0)
    assert g > 200 and r < 100                      # green
    assert flag_color(c, 2.0)[0] > 200              # the other one stays red


def test_window_shows_the_flags_and_lights_the_hovered_one():
    QApplication.instance() or QApplication([])
    w = MainWindow(load_config())
    w._add_cut(3.0, 500)
    canvas = w.waveform.canvas
    assert len(canvas._cut_flags) == 1
    row = w.cut_list_layout.itemAt(0).widget()
    QApplication.sendEvent(row, QEnterEvent(QPointF(1, 1), QPointF(1, 1), QPointF(1, 1)))
    assert canvas._active_cut == 0
    QApplication.sendEvent(row, QEvent(QEvent.Type.Leave))
    assert canvas._active_cut == -1
    w.deleteLater()     # not close(): closeEvent saves the window layout / session to the user's real settings
