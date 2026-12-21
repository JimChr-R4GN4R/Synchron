"""Loading a video without a dub clears the previous dub (a new project must not play the old one)."""
from __future__ import annotations

from PySide6.QtWidgets import QApplication

from synchron.gui.player_widget import PreviewPlayer


def test_empty_path_clears_the_previous_source():
    QApplication.instance() or QApplication([])
    p = PreviewPlayer()
    p.load("old.mp4", "old_dub.ac3")
    p.load("new.mp4", "")
    assert p._audio.source().isEmpty()
