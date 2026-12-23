"""First sound of the video and the dub: finding it, matching the two and keeping them matched."""
from __future__ import annotations

import shutil
import subprocess

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from synchron.config import load_config
from synchron.core import sync_engine
from synchron.core.ffmpeg_utils import FFTools
from synchron.core.video_processor import Exporter
from synchron.gui import hdwave
from synchron.models import ExportSettings, MediaInfo, SyncProfile, SyncSettings
from synchron.ui.cuts import video_pos_of_src
from synchron.ui.starts import StartLock, fmt_start, matching_offset_ms
from synchron.ui.window import MainWindow

FFMPEG, FFPROBE = shutil.which("ffmpeg"), shutil.which("ffprobe")
RATE = 8000


def sound(silence: float, loud: float = 0.5, first: float | None = None) -> hdwave.HD:
    """``silence`` seconds, then a tone; it starts with half a second at the level ``first``."""
    tone = np.sin(np.arange(RATE * 2) * 0.5).astype(np.float32) * loud
    if first is not None:
        tone[:RATE // 2] *= first / loud
    return hdwave.HD(np.concatenate([np.zeros(int(silence * RATE), np.float32), tone]), RATE)


# ------------------------------------------------------------------ finding it
def test_the_first_sound_is_found_even_if_it_is_quiet():
    assert sound(3).first_sound() == pytest.approx(3, abs=0.005)
    assert sound(3, first=0.002).first_sound() == pytest.approx(3, abs=0.005)
    assert sound(0).first_sound() == pytest.approx(0, abs=0.005)


def test_silence_and_a_lone_click_are_not_a_start():
    assert hdwave.HD(np.zeros(RATE, np.float32), RATE).first_sound() is None
    assert hdwave.HD(np.zeros(0, np.float32), RATE).first_sound() is None
    hd = sound(3)
    raw = hd.raw.copy()
    raw[RATE] = 0.4
    assert hdwave.HD(raw, RATE).first_sound() == pytest.approx(3, abs=0.005)


def test_times_are_shown_with_hundredths():
    assert [fmt_start(t) for t in (0, 125.5, 59.999, 7200)] == ["0:00.00", "2:05.50", "1:00.00", "2:00:00.00"]


# ------------------------------------------------------------------ the lock
@pytest.mark.parametrize("cuts", [[], [{"src": 100.0, "gap_ms": 700.0}], [{"src": 400.0, "gap_ms": 700.0}]])
def test_the_start_stays_when_the_speed_changes(cuts):
    lock, tempo = StartLock(), 1.0
    lock.set(300.0)
    offset = matching_offset_ms(120.0, 300.0, cuts, tempo)
    assert lock.follow(offset, tempo, cuts) == offset
    for tempo in (23.976 / 25, 1.0, 1.5, 0.5):
        offset = round(lock.follow(offset, tempo, cuts), 1)         # the offset field keeps one decimal
        assert video_pos_of_src(cuts, 300.0, offset, tempo) == pytest.approx(120.0, abs=0.0001)
        assert lock.follow(offset, tempo, cuts) == offset


def test_an_offset_set_by_hand_moves_the_held_place():
    lock = StartLock()
    lock.set(300.0)
    lock.follow(0.0, 1.0, [])
    lock.follow(-500.0, 1.0, [])
    assert video_pos_of_src([], 300.0, lock.follow(-500.0, 0.96, []), 0.96) == pytest.approx(299.5)


# ------------------------------------------------------------------ the window
@pytest.fixture
def window(monkeypatch):
    QApplication.instance() or QApplication([])
    w = MainWindow(load_config())
    monkeypatch.setattr(w, "_probe", lambda p: MediaInfo(p, duration=6000, fps=23.976, has_audio=True))
    for quiet in ("_remember_dir", "_load_waveform", "_reload_preview", "_schedule_preview"):
        monkeypatch.setattr(w, quiet, lambda *a, **k: None)         # no files, no user settings
    w._autosave.timeout.disconnect()
    w.set_video("v")
    w.set_dub("d")
    w.starts.set_found("video", 120.0)
    w.starts.set_found("dub", 300.0)
    yield w
    w.deleteLater()     # not close(): closeEvent saves to the user's real settings


def start_on_video(w) -> float:
    s = w.sync_settings()
    return video_pos_of_src(s.cuts, 300.0, s.offset_ms, sync_engine.build_plan(s).tempo)


def test_match_then_change_the_fps(window):
    window.starts.match_btn.click()
    assert window.offset_spin.value() == -180000 and window.starts.lock.isChecked()
    window.audio_fps.setCurrentText("25")
    window.fps_enable.setChecked(True)
    assert window.offset_spin.value() != -180000
    assert start_on_video(window) == pytest.approx(120.0, abs=0.0001)
    window.str_enable.setChecked(True)
    window.str_factor.setValue(1.01)
    assert start_on_video(window) == pytest.approx(120.0, abs=0.0001)
    window.fps_enable.setChecked(False)
    window.str_enable.setChecked(False)
    assert window.offset_spin.value() == -180000


def test_without_the_lock_the_offset_is_left_alone(window):
    window.starts.match_btn.click()
    window.starts.lock.setChecked(False)
    window.audio_fps.setCurrentText("25")
    window.fps_enable.setChecked(True)
    assert window.offset_spin.value() == -180000


def test_undo_brings_back_speed_and_offset_together(window):
    window._hist_reset()
    window.starts.match_btn.click()
    window._hist_push()
    window.audio_fps.setCurrentText("25")
    window.fps_enable.setChecked(True)
    window._hist_push()
    changed = window.offset_spin.value()
    window.undo()
    assert (window.offset_spin.value(), window.fps_enable.isChecked()) == (-180000, False)
    window.redo()
    assert (window.offset_spin.value(), window.fps_enable.isChecked()) == (changed, True)
    window.undo()
    window.undo()
    assert window.offset_spin.value() == 0 and not window.starts.lock.isChecked()


def test_the_lock_is_saved_and_works_before_the_waveform_is_read_again(window):
    saved = SyncSettings.from_dict(
        SyncSettings(offset_ms=-180000, video_fps=23.976, audio_fps=25, locked_start=300.0).to_dict())
    window.starts.clear("dub")
    window.apply_settings(saved, ExportSettings())
    assert window.starts.lock.isChecked() and window.offset_spin.value() == -180000
    window.fps_enable.setChecked(True)
    assert start_on_video(window) == pytest.approx(120.0, abs=0.0001)
    assert SyncSettings.from_dict({"offset_ms": 1}).locked_start is None        # older files


def test_another_dub_is_not_held_by_the_old_ones_start(window):
    window.starts.match_btn.click()
    window.set_dub("other")
    assert window.sync_settings().locked_start is None and not window.starts.lock.isChecked()
    assert not window.starts.match_btn.isEnabled()


def test_a_silent_file_cannot_be_matched(window):
    window.starts.set_found("video", None)
    assert not window.starts.match_btn.isEnabled() and window.starts.lock.isEnabled()


# ------------------------------------------------------------------ with real files
@pytest.mark.skipif(not (FFMPEG and FFPROBE), reason="needs ffmpeg")
@pytest.mark.parametrize("late_track", [False, True])
def test_the_exported_dub_starts_with_the_video(tmp_path, late_track):
    """The video's sound starts at 2 s (as silence, or as a track that starts later), the dub's at 5 s."""
    v, d, out = str(tmp_path / "v.mkv"), str(tmp_path / "d.wav"), str(tmp_path / "o.mkv")
    ff = [FFMPEG, "-v", "error", "-y"]
    video_sound = (["-itsoffset", "2", "-f", "lavfi", "-i", "sine=d=8"] if late_track
                   else ["-f", "lavfi", "-i", "sine=d=8,adelay=2000"])
    subprocess.run([*ff, "-f", "lavfi", "-i", "testsrc=s=160x120:r=25:d=10", *video_sound, "-map", "0:v",
                    "-map", "1:a", "-c:v", "mpeg4", "-c:a", "pcm_s16le", v], check=True)
    subprocess.run([*ff, "-f", "lavfi", "-i", "sine=d=6,adelay=5000", d], check=True)
    video = hdwave.decode(FFMPEG, v, RATE, on_video_time=True).first_sound()
    dub = hdwave.decode(FFMPEG, d, RATE).first_sound()
    assert (video, dub) == (pytest.approx(2, abs=0.01), pytest.approx(5, abs=0.01))
    sync = SyncSettings(video_fps=23.976, audio_fps=25.0, enable_fps_conversion=True)
    sync.offset_ms = matching_offset_ms(video, dub, [], sync_engine.build_plan(sync).tempo)
    prof = SyncProfile(video_path=v, audio_path=d, sync=sync,
                       export=ExportSettings(container="mkv", audio_codec="flac"))
    Exporter(FFTools(FFMPEG, FFPROBE), stretch_backend="ffmpeg").export(prof, out)
    assert hdwave.decode(FFMPEG, out, RATE, on_video_time=True).first_sound() == pytest.approx(2, abs=0.05)
