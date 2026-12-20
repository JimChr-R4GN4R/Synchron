"""The preview plays only the sound of the dub, even when the dub file also has a picture
(a video used as the dub, or a cover image stored as a one-frame video track, as in some .mp4)."""
from __future__ import annotations

import shutil
import subprocess
import time

import pytest
from PySide6.QtWidgets import QApplication

from synchron.gui.player_widget import PreviewPlayer

FFMPEG = shutil.which("ffmpeg")
pytestmark = pytest.mark.skipif(not FFMPEG, reason="needs ffmpeg")


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    d = tmp_path_factory.mktemp("dub")

    def ff(*args):
        subprocess.run([FFMPEG, "-v", "error", "-y", *args], check=True)
    ff("-f", "lavfi", "-i", "sine=f=440:r=48000", "-t", "5", "-c:a", "ac3", str(d / "a.ac3"))
    ff("-f", "lavfi", "-i", "testsrc=s=320x240:r=1", "-frames:v", "1", str(d / "cover.jpg"))
    # like the user's el.mp4: AC3 + MJPEG with one frame, not marked as a cover
    ff("-i", str(d / "a.ac3"), "-i", str(d / "cover.jpg"), "-map", "0:a", "-map", "1:v", "-c", "copy",
       str(d / "cover.mp4"))
    ff("-f", "lavfi", "-i", "testsrc=s=320x240:r=25", "-i", str(d / "a.ac3"), "-t", "5", "-map", "0:v",
       "-map", "1:a", "-c:v", "mpeg4", "-c:a", "copy", str(d / "video.mp4"))
    ff("-i", str(d / "a.ac3"), "-c", "copy", str(d / "plain.mka"))
    return d


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def wait_tracks(player, video: bool, timeout=8.0):
    """Process events until the dub player has read the file's tracks."""
    a = player._audio
    end = time.time() + timeout
    while time.time() < end:
        QApplication.processEvents()
        if a.audioTracks() and (bool(a.videoTracks()) == video):
            for _ in range(10):                 # let tracksChanged reach the slot
                QApplication.processEvents()
            return a
        time.sleep(0.02)
    pytest.skip("the Qt multimedia backend didn't open the file here")


@pytest.mark.parametrize("name", ["cover.mp4", "video.mp4"])
def test_picture_of_the_dub_is_switched_off(app, media, name):
    p = PreviewPlayer()
    p.load("", str(media / name))
    a = wait_tracks(p, video=True)
    assert len(a.videoTracks()) == 1
    assert a.activeVideoTrack() == -1
    assert a.activeAudioTrack() == 0            # the sound itself stays on


def test_dub_with_sound_only_is_untouched(app, media):
    p = PreviewPlayer()
    p.load("", str(media / "plain.mka"))
    a = wait_tracks(p, video=False)
    assert a.activeVideoTrack() == -1 and a.activeAudioTrack() == 0


def test_also_after_swapping_the_dub(app, media):
    p = PreviewPlayer()
    p.load("", str(media / "plain.mka"))
    wait_tracks(p, video=False)
    p.swap_audio(str(media / "cover.mp4"))
    a = wait_tracks(p, video=True)
    assert a.activeVideoTrack() == -1
