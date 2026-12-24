"""Reading a media file with ffprobe: what is found, unreadable files, no console window, replaced files."""
from __future__ import annotations

import os
import shutil
import subprocess

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from synchron.config import load_config
from synchron.core import codecs as C
from synchron.core import ffmpeg_utils
from synchron.core.ffmpeg_utils import FFmpegError, FFTools
from synchron.core.video_processor import probe
from synchron.ui.window import MainWindow

needs_ffmpeg = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
TOOLS = FFTools("ffmpeg", "ffprobe")


def make(path, video: str, *audio: str) -> str:
    """A second of film with a sound track for each codec of ``audio``."""
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x180:r=25:d=1",
           "-f", "lavfi", "-i", "sine=r=48000:d=1", "-map", "0", "-c:v", video]
    for i, codec in enumerate(audio):
        cmd += ["-map", "1", f"-c:a:{i}", codec]
    subprocess.run([*cmd, str(path)], check=True)
    return path.as_posix()


@needs_ffmpeg
def test_what_a_film_has(tmp_path):
    info = probe(TOOLS, make(tmp_path / "ταινία.mkv", "mpeg4", "ac3"))
    assert (info.has_video, info.width, info.height, info.fps) == (True, 320, 180, 25.0)
    assert (info.has_audio, info.sample_rate, info.channels) == (True, 48000, 1)
    assert info.duration == pytest.approx(1.0, abs=0.1)


@needs_ffmpeg
def test_a_file_that_is_not_media(tmp_path):
    (tmp_path / "x.mkv").write_text("not a film")
    with pytest.raises(FFmpegError, match="Invalid data"):
        probe(TOOLS, str(tmp_path / "x.mkv"))


def test_ffprobe_that_cannot_start():
    with pytest.raises(FFmpegError):
        probe(FFTools("no-such-ffmpeg", "no-such-ffprobe"), "film.mkv")


def test_no_console_window(monkeypatch):
    """On Windows the package has no console, so an ffprobe started without the flag opens one."""
    monkeypatch.setattr(ffmpeg_utils, "_no_window_kwargs", lambda: {"creationflags": 7})
    seen = []

    def popen(cmd, **kwargs):
        seen.append(kwargs.get("creationflags"))
        raise OSError("not started in this test")
    monkeypatch.setattr(subprocess, "Popen", popen)
    with pytest.raises(FFmpegError):
        probe(TOOLS, "film.mkv")
    assert seen == [7]


@needs_ffmpeg
def test_a_replaced_video_is_read_again(tmp_path):
    QApplication.instance() or QApplication([])
    w = MainWindow(load_config())
    w._autosave.timeout.disconnect()
    w.settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)     # not the user's
    w.tools = TOOLS
    w._load_waveform = lambda *a, **k: None
    w._reload_preview = lambda *a, **k: None
    film = make(tmp_path / "film.mkv", "mpeg4", "ac3", "ac3")
    w.set_video(film)
    assert len(C.probe_video(film, "ffprobe")["audio"]) == 2
    make(tmp_path / "film.mkv", "mjpeg", "ac3")
    w.set_video(film)
    now = C.probe_video(film, "ffprobe")
    assert (now["vcodec"], len(now["audio"])) == ("mjpeg", 1)
    w.deleteLater()     # not close(): closeEvent saves to the user's real settings
