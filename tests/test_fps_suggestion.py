"""The automatic fps suggestion: "Apply" fills in both fps and turns the correction on."""
from __future__ import annotations

from types import SimpleNamespace

from PySide6.QtWidgets import QApplication

from synchron.config import load_config
from synchron.ui.window import MainWindow


def test_apply_sets_both_fps_and_turns_the_correction_on():
    QApplication.instance() or QApplication([])
    w = MainWindow(load_config())
    w.video_info = SimpleNamespace(fps=23.976, duration=6000.0)
    w.dub_info = SimpleNamespace(duration=6000.0 * 23.976 / 25)      # made for the 25 fps version
    w._on_change(mark=False)
    assert w._suggestion == ("25", "23.976")
    w.suggest_btn.click()
    assert (w.audio_fps.currentText(), w.video_fps.currentText()) == ("25", "23.976")
    assert w.fps_enable.isChecked() and w._suggestion is None
    w.deleteLater()     # not close(): closeEvent saves to the user's real settings
