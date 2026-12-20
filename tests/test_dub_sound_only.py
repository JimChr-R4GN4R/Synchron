"""The preview plays only the sound of a dub that also has a picture (a video, or a cover in an .mp4)."""
from __future__ import annotations

import shutil
import subprocess
import time

import pytest
from PySide6.QtWidgets import QApplication

from synchron.gui.player_widget import PreviewPlayer

FFMPEG = shutil.which("ffmpeg")


@pytest.mark.skipif(not FFMPEG, reason="needs ffmpeg")
def test_picture_of_the_dub_is_switched_off(tmp_path):
    app = QApplication.instance() or QApplication([])
    a, jpg, dub = tmp_path / "a.ac3", tmp_path / "c.jpg", tmp_path / "dub.mp4"
    ff = [FFMPEG, "-v", "error", "-y"]
    subprocess.run(ff + ["-f", "lavfi", "-i", "sine", "-t", "3", "-c:a", "ac3", str(a)], check=True)
    subprocess.run(ff + ["-f", "lavfi", "-i", "testsrc=s=320x240", "-frames:v", "1", str(jpg)], check=True)
    # like the user's el.mp4: AC3 + one MJPEG frame stored as a normal video track
    subprocess.run(ff + ["-i", str(a), "-i", str(jpg), "-map", "0", "-map", "1", "-c", "copy", str(dub)], check=True)
    p = PreviewPlayer()
    p.load("", str(dub))
    end = time.time() + 8
    while not p._audio.videoTracks() and time.time() < end:
        app.processEvents()
        time.sleep(0.02)
    if not p._audio.videoTracks():
        pytest.skip("the Qt multimedia backend didn't open the file here")
    for _ in range(10):
        app.processEvents()
    assert p._audio.activeVideoTrack() == -1 and p._audio.activeAudioTrack() == 0
