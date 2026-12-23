"""Loading a video without a dub clears the previous dub (a new project must not play the old one)."""
from __future__ import annotations

from PySide6.QtWidgets import QApplication

from synchron.config import load_config
from synchron.gui.player_widget import PreviewPlayer
from synchron.ui.window import MainWindow


def test_empty_path_clears_the_previous_source():
    QApplication.instance() or QApplication([])
    p = PreviewPlayer()
    p.load("old.mp4", "old_dub.ac3")
    p.load("new.mp4", "")
    assert p._audio.source().isEmpty()
    p.load("", "")
    assert p._video.source().isEmpty()


def test_a_preview_finished_after_new_project_is_ignored(tmp_path):
    QApplication.instance() or QApplication([])
    old = tmp_path / "old_preview.wav"
    old.write_bytes(b"")                            # the window only uses a preview file that exists
    w = MainWindow(load_config())
    w._preview_token += 1
    token = w._preview_token                        # the old project's preview is still being prepared
    w._reset(keep_session=True)                     # New project (keep the user's real session file)
    w._on_preview_ready(str(old), token, 1.0)
    assert w._preview_audio is None and w.player._audio.source().isEmpty()
    w.deleteLater()     # not close(): closeEvent saves to the user's real settings
