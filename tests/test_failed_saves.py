"""A save that fails is shown, and "Save as" leaves the project with the file that it had."""
from __future__ import annotations

from PySide6.QtWidgets import QFileDialog
from test_dub_track import window  # noqa: F401


def test_a_save_that_fails(window, tmp_path, monkeypatch):  # noqa: F811
    shown, chosen = [], []
    monkeypatch.setattr(window, "_error", shown.append)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(chosen[-1]), ""))
    chosen.append(tmp_path / "old.synchronproj")
    assert window.save_project_as() and not shown
    chosen.append(tmp_path / "no such folder" / "new.synchronproj")
    assert not window.save_project_as() and len(shown) == 1
    assert window.project_path == str(chosen[0]) and window.save_project()
    window.save_preset()
    assert len(shown) == 2
