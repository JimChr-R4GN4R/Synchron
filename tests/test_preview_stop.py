"""A preview that isn't needed any more is stopped, and leaves no file behind."""
from __future__ import annotations

import shutil
import subprocess
import sys
import time

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from synchron.config import load_config
from synchron.core.ffmpeg_utils import FFTools
from synchron.ui import cuts
from synchron.ui.cuts import CutPreviewWorker
from synchron.ui.window import MainWindow


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
@pytest.mark.parametrize("stop", [False, True])
def test_a_stopped_preview_says_nothing_and_leaves_no_file(tmp_path, stop):
    dub, out, said = str(tmp_path / "d.wav"), tmp_path / "p.wav", []
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=d=2", dub], check=True)
    w = CutPreviewWorker("ffmpeg", dub, [{"src": 1.0, "gap_ms": 100}], 1.0, str(out), 1)
    w.done.connect(lambda *_: said.append("done"))
    w.failed.connect(said.append)
    if stop:
        w.stop()
    w.run()
    assert (said, out.exists()) == (([], False) if stop else (["done"], True))


def test_a_preview_stopped_when_it_was_just_ready_leaves_no_file(tmp_path, monkeypatch):
    out, said = tmp_path / "p.wav", []
    w = CutPreviewWorker("ffmpeg", "d.wav", [], 1.0, str(out), 1)

    def ready(*_, **__):
        out.write_bytes(b"sound")
        w.stop()
    monkeypatch.setattr(cuts, "make_preview", ready)
    w.done.connect(lambda *_: said.append("done"))
    w.run()
    assert not said and not out.exists()


def test_stopping_does_not_wait_for_the_end(tmp_path, monkeypatch):
    """A whole film takes half a minute."""
    real, w = cuts.run_streaming, CutPreviewWorker("ffmpeg", "d.wav", [], 1.0, str(tmp_path / "p.wav"), 1)
    slow = [sys.executable, "-c", "import time; time.sleep(20)"]
    monkeypatch.setattr(cuts, "run_streaming", lambda cmd, *rest: real(slow, *rest))
    w.start()
    time.sleep(0.3)
    w.stop()
    assert w.wait(3000)


def test_a_new_preview_or_project_stops_the_older_one(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    w, started = MainWindow(load_config()), []
    w.settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)      # not the user's
    w._autosave.timeout.disconnect()
    monkeypatch.setattr(w, "_start_worker", started.append)
    w.tools, w.profile.audio_path, w.cuts = FFTools("ffmpeg", "ffprobe"), "d.wav", [{"src": 1.0, "gap_ms": 100}]
    w._render_preview()
    w._render_preview()
    assert [p._stopped for p in started] == [True, False]
    w._reset()
    assert [p._stopped for p in started] == [True, True]
    w.deleteLater()     # not close(): closeEvent saves to the user's real settings
