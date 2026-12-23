"""The "Dub is ... fps" buttons set the dub's fps and take the video's from the file."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication, QPushButton

from synchron.config import load_config
from synchron.i18n import tr
from synchron.ui.window import MainWindow


@pytest.mark.parametrize("key, dub", [("fps.preset_pal", "25"), ("fps.preset_rev", "23.976")])
def test_button_sets_the_dub_and_keeps_the_videos_own_fps(key, dub):
    QApplication.instance() or QApplication([])
    w = MainWindow(load_config())
    w.video_info = SimpleNamespace(fps=24.0, duration=0.0)
    button = next(b for b in w.speed_section.findChildren(QPushButton) if b.text() == tr(key))
    assert f"{dub} fps" in button.text()
    button.click()
    assert w.fps_enable.isChecked()
    assert (w.audio_fps.currentText(), w.video_fps.currentText()) == (dub, "24")
    w.deleteLater()     # not close(): closeEvent saves to the user's real settings
