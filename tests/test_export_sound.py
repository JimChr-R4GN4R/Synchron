"""Exporting: the window with the settings, and only the dub's sound from the arrow next to Export."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import json
import shutil
import subprocess
from dataclasses import replace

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
from synchron.i18n import IS_MAC
from synchron.models import ExportSettings, MediaInfo, SyncProfile, SyncSettings
from synchron.ui import window as W
from synchron.ui.export_dialog import ExportDialog, Outcome, last_choice, outcome, remember_choice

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


def choose(monkeypatch, path, **settings):
    """What the two windows answer: the settings, then the file."""
    asked = []

    def answer(ex, sound, explain, _parent=None):
        asked.append(ex)
        return replace(ex, **settings)
    monkeypatch.setattr(W, "ask_settings", answer)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(path), ""))
    return asked


def test_the_choices_are_kept_for_the_next_export(window, monkeypatch, tmp_path):
    asked = choose(monkeypatch, tmp_path / "out", container="mkv", audio_codec="flac", dub_language="eng")
    window.export()
    assert window.jobs[0].output == str(tmp_path / "out.mkv") and window.isWindowModified()
    window._reset()                                         # a new project
    assert window.export_settings() == last_choice(window.settings) == replace(asked[0], container="mkv",
                                                                               audio_codec="flac", dub_language="eng")


def test_the_sound_has_choices_of_its_own(window, monkeypatch, tmp_path):
    before = window.export_settings()
    choose(monkeypatch, tmp_path / "out", container="mp3", audio_bitrate="256k")
    window.export_arrow.menu_.actions()[0].trigger()
    job = window.jobs[0]
    assert job.output == str(tmp_path / "out.mp3") and job._profile.export.audio_bitrate == "256k"
    assert window.export_settings() == before == window.profile.export and not window.isWindowModified()
    asked = choose(monkeypatch, "")
    window.export_sound()
    assert asked[0].container == "mp3" and asked[0].audio_bitrate == "256k"
    window._reset()
    assert window.export_settings() == before               # not the bitrate of the sound


def test_a_saved_project_keeps_its_own(window, monkeypatch, tmp_path):
    project = str(tmp_path / "p.synchronproj")
    window._export = ExportSettings(container="mkv", audio_codec="opus")
    window._write_project(project)
    window._export = ExportSettings(audio_codec="auto")
    remember_choice(window.settings, ExportSettings(container="mp4", audio_codec="ac3"))
    monkeypatch.setattr(window, "_locate", lambda p: "")
    assert window.open_project(project, ask=False)
    assert (window.export_settings().container, window.export_settings().audio_codec) == ("mkv", "opus")


def test_undo_does_not_bring_back_old_export_settings(window, monkeypatch):
    window._hist_reset()
    window.offset_spin.setValue(500)
    choose(monkeypatch, "", container="mkv")
    window.export()
    window.undo()
    assert window.offset_spin.value() == 0 and window.export_settings().container == "mkv"


def test_cancelling_changes_and_exports_nothing(window, monkeypatch, tmp_path):
    choose(monkeypatch, tmp_path / "out", container="mkv")
    monkeypatch.setattr(W, "ask_settings", lambda *a: None)
    before = window.export_settings()
    window.export()
    window.export_sound()
    assert not window.jobs and not window.errors and window.export_settings() == before
    assert not window.settings.contains("export/video")


def test_damaged_or_foreign_choices_are_not_used(window):
    window.settings.setValue("export/video", "{oops")
    assert last_choice(window.settings) == ExportSettings(audio_codec="auto")
    foreign = "aac-mf" if IS_MAC else "aac-at"              # an encoder of the other system
    remember_choice(window.settings, ExportSettings(container="mka", audio_codec=foreign))
    ex = last_choice(window.settings)
    assert (ex.container, ex.audio_codec) == ("mp4", "auto")


def test_the_original_files_are_never_written_over(window, monkeypatch, tmp_path):
    choose(monkeypatch, tmp_path / "d.wav", container="wav")
    window.export_sound()
    assert not window.jobs and len(window.errors) == 1
    choose(monkeypatch, tmp_path / "v.mkv", container="mkv")
    window.export()
    assert not window.jobs and len(window.errors) == 2


def test_the_arrow_is_there_only_when_it_can_be_used(window, monkeypatch, tmp_path):
    assert window.export_arrow.isEnabled() and not window.export_arrow.isHidden()
    assert window.export_btn.joined == Qt.Edge.RightEdge
    choose(monkeypatch, tmp_path / "out", container="wav")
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


# ------------------------------------------------------------------ the window with the settings
def shown(dialog) -> set[str]:
    names = ("container", "codec", "bitrate", "dub_lang", "copy", "keep", "transcode", "hwaccel", "quality")
    return {n for n in names if not getattr(dialog, n).isHidden()}


def pick(box, value):
    box.setCurrentIndex(box.findData(value))


def test_only_the_settings_that_count_are_shown():
    QApplication.instance() or QApplication([])
    d = ExportDialog(ExportSettings(audio_codec="auto"), False, lambda ex: Outcome(ex.container))
    d.show()
    assert shown(d) == {"container", "codec", "dub_lang", "keep", "transcode"} and d.info.text() == "mp4"
    small = d.height()
    pick(d.codec, "ac3")
    d.transcode.setChecked(True)
    assert shown(d) == {"container", "codec", "bitrate", "dub_lang", "copy", "keep", "transcode", "hwaccel", "quality"}
    assert d.height() > small
    pick(d.codec, "flac")
    assert "bitrate" not in shown(d)
    d.close()
    d = ExportDialog(ExportSettings(container="mp3"), True, lambda ex: Outcome(""))
    d.show()
    assert shown(d) == {"container", "bitrate"}
    pick(d.container, "wav")
    assert shown(d) == {"container"}
    pick(d.container, "mka")
    assert shown(d) == {"container", "codec", "dub_lang"}
    d.close()


def test_the_window_gives_back_what_it_was_given():
    QApplication.instance() or QApplication([])
    ex = ExportSettings(container="mkv", audio_codec="ac3", audio_bitrate="448k", keep_original_audio=True,
                        transcode_video=True, hwaccel="none", video_quality="23", hdr_to_sdr=True,
                        copy_offset_only=False, dub_language="jpn")
    assert ExportDialog(ex, False, lambda e: Outcome("")).settings() == ex


@pytest.mark.parametrize("hdr", [True, False])
def test_only_an_hdr_video_can_be_made_sdr(hdr):
    QApplication.instance() or QApplication([])
    d = ExportDialog(ExportSettings(transcode_video=True), False, lambda ex: Outcome("", hdr=hdr))
    assert d.sdr.isHidden() != hdr


def test_what_cannot_be_exported_cannot_be_chosen(monkeypatch):
    QApplication.instance() or QApplication([])
    info = {"codec": "ac3", "profile": "", "bitrate": 448000, "channels": 6, "layout": "5.1(side)", "rate": 48000}
    monkeypatch.setattr(C, "probe_audio", lambda path, ffprobe, track=0: info)
    monkeypatch.setattr(C, "probe_video", lambda path, ffprobe: {"vcodec": "vp8", "hdr": True, "audio": [], "subs": []})
    plan, profile = sync_engine.build_plan(SyncSettings(offset_ms=5)), SyncProfile(video_path="v", audio_path="d")
    d = ExportDialog(ExportSettings(container="mkv", audio_codec="wavpack", copy_offset_only=False), False,
                     lambda ex: outcome(ex, plan, profile, False, ""))
    assert d.ok.isEnabled() and not d.warning.text().strip("⚠ ")
    pick(d.container, "mp4")                                # neither the video nor WavPack fits
    assert not d.ok.isEnabled() and "VP8" in d.warning.text()
    assert d.sdr.isHidden()
    d.transcode.setChecked(True)
    assert not d.ok.isEnabled() and "WavPack" in d.warning.text() and not d.sdr.isHidden()
    pick(d.codec, "mp3")                                    # 5.1 becomes stereo: allowed, with a warning
    assert d.ok.isEnabled() and "stereo" in d.warning.text()
