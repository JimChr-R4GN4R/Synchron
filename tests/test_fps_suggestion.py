"""The dub's fps is estimated from its length: it fills the field, and "Apply" turns the correction on."""
from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from synchron.config import load_config
from synchron.core.sync_engine import guess_dub_fps
from synchron.models import MediaInfo, SyncSettings
from synchron.persistence import project_store as ps
from synchron.ui.window import FPS_VALUES, MainWindow

FILM = 6000.0


@pytest.mark.parametrize("video, length, expected", [
    (23.976, 23.976 / 25, 25.0), (24.0, 24 / 25, 25.0), (25.0, 25 / 23.976, 23.976),
    (23.976, 1.0, 23.976), (24.0, 1.001, 24.0),         # the same length: no difference to correct
    (23.976, 0.98, None), (25.0, 0.5, 50.0)])
def test_guess_from_the_lengths(video, length, expected):
    assert guess_dub_fps(video, FILM, FILM * length, FPS_VALUES) == expected


def test_no_guess_from_short_clips_or_missing_lengths():
    assert guess_dub_fps(23.976, 30.0, 30.0, FPS_VALUES) is None
    assert guess_dub_fps(23.976, 0.0, 0.0, FPS_VALUES) is None


@pytest.fixture
def window(tmp_path, monkeypatch):
    """A window whose files are "video..." (23.976 fps) and dubs with their length in % of it ("dub95.904")."""
    QApplication.instance() or QApplication([])
    w = MainWindow(load_config())

    def probe(path):
        name = path.replace("\\", "/").split("/")[-1]
        if name == "video":
            return MediaInfo(path, duration=FILM, fps=23.976, has_video=True)
        return MediaInfo(path, duration=FILM * float(name.removeprefix("dub")) / 100, has_audio=True)
    monkeypatch.setattr(w, "_probe", probe)
    monkeypatch.setattr(w, "_locate", lambda p: p)
    for quiet in ("_remember_dir", "_load_waveform", "_reload_preview", "_schedule_preview", "_save_session",
                  "_add_recent"):
        monkeypatch.setattr(w, quiet, lambda *a, **k: None)         # no files, no user settings
    w._autosave.timeout.disconnect()
    yield w
    w.deleteLater()     # not close(): closeEvent saves to the user's real settings


def fields(w):
    return w.audio_fps.currentText(), w.video_fps.currentText(), w.fps_enable.isChecked()


@pytest.mark.parametrize("order", [("video", "dub95.904"), ("dub95.904", "video")])
def test_loading_fills_in_the_guess_but_corrects_nothing_yet(window, order):
    for name in order:
        (window.set_video if name == "video" else window.set_dub)(name)
    assert fields(window) == ("25", "23.976", False)
    assert window._plan().tempo == 1.0
    window.suggest_btn.click()
    assert fields(window) == ("25", "23.976", True) and window._suggestion is None


def test_a_length_that_fits_nothing_keeps_the_videos_fps(window):
    window.set_video("video")
    window.set_dub("dub98")
    assert fields(window) == ("23.976", "23.976", False)
    assert window._suggestion is None and not window.fps_note.isHidden()


def test_a_chosen_fps_is_not_replaced(window):
    window.set_video("video")
    window.fps_enable.setChecked(True)
    window.audio_fps.setCurrentText("24")
    window.set_dub("dub95.904")
    assert fields(window) == ("24", "23.976", True)


@pytest.mark.parametrize("saved, on, expected", [
    (23.976, False, "25"),              # never chosen: estimated
    (24.0, False, "24"), (23.976, True, "23.976")])
def test_opening_a_project_keeps_what_was_chosen(window, tmp_path, saved, on, expected):
    window.profile.video_path, window.profile.audio_path = "video", "dub95.904"
    window.profile.sync = SyncSettings(video_fps=23.976, audio_fps=saved, enable_fps_conversion=on)
    path = str(tmp_path / "p.synchronproj")
    ps.save_profile(window.profile, path)
    assert window.open_project(path, ask=False)
    assert fields(window) == (expected, "23.976", on)


def test_a_presets_video_fps_does_not_hide_the_suggestion(window):
    window.set_video("video")
    window.set_dub("dub95.904")
    window.apply_settings(SyncSettings(), window.export_settings())     # a preset made for a 25 fps video
    assert window._suggestion == ("25", "23.976")
