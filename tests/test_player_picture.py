"""The video shows a picture before the first play and after its end, and the dub stops with it."""
from __future__ import annotations

import shutil
import subprocess
import time

import pytest
from PySide6.QtMultimedia import QMediaPlayer, QVideoFrame
from PySide6.QtWidgets import QApplication

from synchron.ui.player import Player

FFMPEG = shutil.which("ffmpeg")
State = QMediaPlayer.PlaybackState


@pytest.mark.skipif(not FFMPEG, reason="needs ffmpeg")
@pytest.mark.parametrize("sound, in_view", [(0, False), (1.5, False), (1.5, True)])    # 1.5 s: longer than the picture
def test_a_picture_before_the_first_play_and_after_the_end(tmp_path, sound, in_view):
    app = QApplication.instance() or QApplication([])
    video, dub = str(tmp_path / "v.mkv"), str(tmp_path / "d.wav")
    ff = [FFMPEG, "-v", "error", "-f", "lavfi", "-i"]
    also = ["-f", "lavfi", "-i", f"sine=d={sound}"] if sound else []
    subprocess.run([*ff, "testsrc=d=1:s=320x240", *also, "-pix_fmt", "yuv420p", video], check=True)
    subprocess.run([*ff, "sine=d=30", dub], check=True)
    p = Player()
    p.draw_in_view(in_view)
    sink = p._video.videoSink()

    def wait(done) -> bool:
        end = time.monotonic() + 10
        while not done() and time.monotonic() < end:
            app.processEvents()
            time.sleep(0.005)
        return done()

    p.load(video, dub)
    assert wait(lambda: sink.videoFrame().isValid())
    p.play()
    assert wait(lambda: p._video.position() >= p._video.duration() > 0 and not p._playing)
    for _ in range(60):                                 # Qt takes the picture away a little later
        app.processEvents()
        time.sleep(0.005)
    assert sink.videoFrame().isValid() and p._audio.playbackState() != State.PlayingState
    assert sink.videoFrame().startTime() > 900_000      # the last one
    p.seek_ms(300)
    p._on_picture(QVideoFrame())
    assert not p._last_picture.isValid()                # never the picture of another place
    p.seek_ms(p._video.duration())
    p.play()                                            # again from the start
    assert wait(lambda: 0 < p._video.position() < p._video.duration())
    p.stop()
    p.deleteLater()
