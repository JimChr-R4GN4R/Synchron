"""Exporting only the dub's sound: the arrow next to Export, the kinds of file and what is in them."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import json
import shutil
import subprocess

import numpy as np
import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication, QFileDialog

from synchron.config import load_config
from synchron.core import codecs as C
from synchron.core import sync_engine
from synchron.core.audio_processor import decode_mono
from synchron.core.ffmpeg_utils import FFTools
from synchron.core.video_processor import Exporter
from synchron.models import ExportSettings, MediaInfo, SyncProfile, SyncSettings
from synchron.ui import window as W
from synchron.ui.sound_export import sound_target

FFMPEG, FFPROBE = shutil.which("ffmpeg"), shutil.which("ffprobe")


# ------------------------------------------------------------------ what is written
@pytest.mark.parametrize("dub,container,mode,codec", [
    ("mp3", "mp3", "copy", None), ("aac", "mp3", "encode", "mp3"), ("mp3", "wav", "encode", "pcm24"),
    ("pcm_s16le", "wav", "copy", None), ("pcm_f32le", "wav", "encode", "pcm24"), ("ac3", "mka", "copy", None)])
def test_each_kind_of_file_has_its_codec(monkeypatch, dub, container, mode, codec):
    info = {"codec": dub, "profile": "", "bitrate": 192000, "channels": 2, "layout": "stereo", "rate": 48000}
    monkeypatch.setattr(C, "probe_audio", lambda path, ffprobe, track=0: info)
    plan = sync_engine.build_plan(SyncSettings())
    ex = ExportSettings(container=container, audio_codec="auto")
    d = C.audio_decision("d", ex, plan, False, "ffprobe")
    assert d.mode == mode and (d.codec and d.codec.key) == codec


@pytest.mark.parametrize("dub,container", [("mp3", "mp3"), ("pcm_s16le", "wav"), ("ac3", "mka")])
def test_an_offset_is_put_into_the_sound(monkeypatch, dub, container):
    """A copy would lose it: there is no video to be late for."""
    info = {"codec": dub, "profile": "", "bitrate": 192000, "channels": 2, "layout": "stereo", "rate": 48000}
    monkeypatch.setattr(C, "probe_audio", lambda path, ffprobe, track=0: info)
    plan = sync_engine.build_plan(SyncSettings(offset_ms=300))
    d = C.audio_decision("d", ExportSettings(container=container, audio_codec="auto"), plan, False, "ffprobe")
    assert d.mode == "encode"


def test_the_codec_for_the_video_does_not_matter_in_wav_and_mp3(monkeypatch):
    monkeypatch.setattr(C, "probe_audio", lambda path, ffprobe, track=0: None)
    plan = sync_engine.build_plan(SyncSettings(offset_ms=100))
    keys = [C.audio_decision("d", ExportSettings(container=c, audio_codec="flac"), plan, False, "").codec.key
            for c in ("wav", "mp3", "mka")]
    assert keys == ["pcm24", "mp3", "flac"]


@pytest.mark.skipif(not (FFMPEG and FFPROBE), reason="needs ffmpeg")
@pytest.mark.parametrize("container", list(C.SOUND_FILES))
def test_the_sound_is_the_one_in_the_video(tmp_path, container):
    """Offset, speed and cuts included."""
    video, dub = str(tmp_path / "v.mkv"), str(tmp_path / "d.wav")
    make = [FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i"]
    subprocess.run([*make, "testsrc=s=160x120:r=25:d=12", "-c:v", "mpeg4", video], check=True)
    subprocess.run([*make, "aevalsrc='sin(2*PI*300*t)*0.7*lt(mod(t,3),1)|sin(2*PI*300*t)*0.7*lt(mod(t,3),1)':d=10"
                           ":s=48000", dub], check=True)
    sync = SyncSettings(offset_ms=400, cuts=[{"src": 5.0, "gap_ms": 1000.0}], enable_time_stretch=True,
                        stretch_factor=1.05)

    def loudness(kind):
        out = str(tmp_path / f"o.{kind}")
        Exporter(FFTools(FFMPEG, FFPROBE), stretch_backend="ffmpeg").export(
            SyncProfile(video_path=video, audio_path=dub, sync=sync, export=ExportSettings(container=kind)), out)
        sound = np.abs(decode_mono(FFMPEG, out, 8000, True))
        return out, np.array([sound[i:i + 800].max() for i in range(0, 80000, 800)]) > 0.2
    out, alone = loudness(container)
    _, in_video = loudness("mkv")
    assert (alone != in_video).sum() <= 4                   # 0.1 s steps: only at the edges of the beeps
    streams = json.loads(subprocess.run([FFPROBE, "-v", "error", "-show_entries", "stream=codec_type", "-of", "json",
                                         out], capture_output=True, text=True, check=True).stdout)["streams"]
    assert [s["codec_type"] for s in streams] == ["audio"]


# ------------------------------------------------------------------ the window
@pytest.fixture
def window(monkeypatch, tmp_path):
    QApplication.instance() or QApplication([])
    w = W.MainWindow(load_config())
    w._autosave.timeout.disconnect()
    w.settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)     # not the user's
    for name in ("v.mkv", "d.wav"):
        (tmp_path / name).write_bytes(b"original")
    w.profile.video_path, w.profile.audio_path = str(tmp_path / "v.mkv"), str(tmp_path / "d.wav")
    w.video_info = MediaInfo("v", duration=60.0)
    w.exporter = w.exporter or Exporter(FFTools("ffmpeg", "ffprobe"))
    w.errors, w.jobs = [], []
    monkeypatch.setattr(w, "_error", w.errors.append)
    monkeypatch.setattr(w, "_start_worker", w.jobs.append)
    w._update_export_buttons()
    yield w
    w.deleteLater()     # not close(): closeEvent saves to the user's real settings


def choose(monkeypatch, path, kind):
    """What the dialog answers."""
    def answer(_parent, _title, _default, filters):
        return str(path), next((f for f in filters.split(";;") if f.endswith(f"(*.{kind})")), "")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", answer)


def test_a_typed_ending_wins():
    assert sound_target("a.MP3", "wav") == ("a.MP3", "mp3")
    assert sound_target("Film 1.5", "wav") == ("Film 1.5.wav", "wav")
    assert sound_target("a", "mka") == ("a.mka", "mka")


def test_the_settings_of_the_video_stay(window, monkeypatch, tmp_path):
    before = window.export_settings()
    choose(monkeypatch, tmp_path / "out", "mp3")
    window.export_arrow.menu_.actions()[0].trigger()
    job = window.jobs[0]
    assert job.output == str(tmp_path / "out.mp3") and job._profile.export.container == "mp3"
    assert window.export_settings() == before and window.profile.export.container == before.container


def test_cancelling_the_dialog_exports_nothing(window, monkeypatch):
    choose(monkeypatch, "", "wav")
    window.export_sound()
    assert not window.jobs and not window.errors


def test_the_original_files_are_never_written_over(window, monkeypatch, tmp_path):
    choose(monkeypatch, tmp_path / "d.wav", "wav")
    window.export_sound()
    assert not window.jobs and len(window.errors) == 1
    choose(monkeypatch, tmp_path / "v.mkv", "mkv")
    window.container.setCurrentIndex(window.container.findData("mkv"))
    window.export()
    assert not window.jobs and len(window.errors) == 2


def test_the_arrow_is_there_only_when_it_can_be_used(window, monkeypatch, tmp_path):
    assert window.export_arrow.isEnabled() and not window.export_arrow.isHidden()
    assert window.export_btn.joined == Qt.Edge.RightEdge
    choose(monkeypatch, tmp_path / "out", "wav")
    monkeypatch.setattr(window, "_exporting", lambda: True)
    window.export_sound()
    window._on_change()                                     # a change meanwhile must not turn them on
    assert window.export_arrow.isHidden() and window.export_btn.joined == Qt.Edge(0)
    assert not (window.export_btn.isEnabled() or window.a_export.isEnabled() or window.a_export_sound.isEnabled())
    monkeypatch.undo()
    window._export_finished()
    assert not window.export_arrow.isHidden() and window.a_export_sound.isEnabled()
    window.profile.audio_path = ""
    window._update_export_buttons()
    assert not window.export_arrow.isEnabled() and not window.a_export_sound.isEnabled()
