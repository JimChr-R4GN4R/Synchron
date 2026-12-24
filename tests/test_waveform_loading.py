"""Each waveform lane shows that it is loading until its own file has been read."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from synchron.config import load_config
from synchron.gui.hdwave import HD
from synchron.gui.waveform_widget import WaveformWidget
from synchron.ui import window
from synchron.ui.window import MainWindow

PEAKS = np.ones(100, dtype=np.float32)


class FakeWorker(QObject):
    """Stands in for HDWorker: the test decides when the file has been read."""
    done, failed, finished = Signal(object), Signal(str), Signal()

    def __init__(self, *_args, **_options):
        super().__init__()

    def start(self):
        pass


@pytest.fixture
def win(monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(window, "HDWorker", FakeWorker)
    w = MainWindow(load_config())
    w.tools = SimpleNamespace(ffmpeg="ffmpeg", ffprobe="ffprobe")
    yield w
    w.deleteLater()     # not close(): closeEvent saves to the user's real settings


def load(w, video):
    w._load_waveform("file", video=video)
    return w._wave_loads["video" if video else "dub"]


def hd(seconds):
    return HD(np.ones(8000 * seconds, dtype=np.float32), 8000)


def test_each_lane_on_its_own():
    QApplication.instance() or QApplication([])
    w = WaveformWidget()
    c = w.canvas
    w.set_dub_waveform(PEAKS, 10.0)
    w.start_loading("video")
    w.start_loading("dub")
    assert c._loading == {"video", "dub"} and c._dub_dur == 0 and c._dots_timer.isActive()
    w.set_dub_waveform(PEAKS, 10.0)
    assert c._loading == {"video"}
    w.clear_video_waveform()
    assert not c._loading and not c._dots_timer.isActive()


def test_it_is_drawn_in_the_loading_lane():
    QApplication.instance() or QApplication([])
    w = WaveformWidget()
    w.canvas.resize(600, 200)
    empty = w.canvas.grab().toImage()
    w.start_loading("dub")
    loading = w.canvas.grab().toImage()
    changed = [y for y in range(200) if any(empty.pixel(x, y) != loading.pixel(x, y) for x in range(200, 400))]
    assert changed and min(changed) > 100               # only in the lower (dub) lane


def test_window_shows_loading_until_the_file_is_read(win):
    v, d = load(win, True), load(win, False)
    c = win.waveform.canvas
    assert c._loading == {"video", "dub"}
    v.done.emit(hd(2))
    assert c._loading == {"dub"} and c._video_dur == 2
    d.failed.emit("unreadable")
    assert not c._loading


def test_only_the_last_chosen_file_counts(win):
    first, second = load(win, False), load(win, False)
    c = win.waveform.canvas
    first.done.emit(hd(1))
    first.failed.emit("late error")
    assert c._loading == {"dub"} and win._dub_hd is None
    second.done.emit(hd(3))
    assert not c._loading and c._dub_dur == 3


def test_new_project_ignores_a_file_still_loading(win):
    d = load(win, False)
    win._reset(keep_session=True)                       # keep the user's real session file
    d.done.emit(hd(1))
    assert win._dub_hd is None and win.waveform.canvas._dub_dur == 0 and not win.waveform.canvas._loading
