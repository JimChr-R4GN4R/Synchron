"""The main video's picture: HDR in the same colours as the dub's picture, and a small copy of a large picture."""
from __future__ import annotations

import os
import shutil

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PySide6.QtCore import QSize
from PySide6.QtGui import QColor
from PySide6.QtMultimedia import QtVideo, QVideoFrame, QVideoFrameFormat
from PySide6.QtWidgets import QApplication

from synchron.core.ffmpeg_utils import run_capture
from synchron.core.hdr import HDR_FILTER
from synchron.ui import video_frame as vf

PQ, HLG = QVideoFrameFormat.ColorTransfer.ColorTransfer_ST2084, QVideoFrameFormat.ColorTransfer.ColorTransfer_STD_B67
SDR = QVideoFrameFormat.ColorTransfer.ColorTransfer_BT709
needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


@pytest.fixture(autouse=True)
def app():
    return QApplication.instance() or QApplication([])


def frame(levels: list[int], transfer, blue=512, red=512, size=(1280, 64), brightest=1000.0, angle=0,
          mirrored=False) -> QVideoFrame:
    """Upright stripes with these 10-bit levels."""
    ten = transfer != SDR
    form = QVideoFrameFormat(QSize(*size), QVideoFrameFormat.PixelFormat.Format_P010 if ten else
                             QVideoFrameFormat.PixelFormat.Format_NV12)
    form.setColorTransfer(transfer)
    form.setColorRange(QVideoFrameFormat.ColorRange.ColorRange_Video)
    space = QVideoFrameFormat.ColorSpace
    form.setColorSpace(space.ColorSpace_BT2020 if ten else space.ColorSpace_BT709)
    form.setMaxLuminance(brightest)
    form.setRotation(QtVideo.Rotation(angle))
    form.setMirrored(mirrored)
    f = QVideoFrame(form)
    assert f.map(QVideoFrame.MapMode.WriteOnly)
    up, down = (6, 0) if ten else (0, 2)
    vf._plane(f, 0)[:, :size[0]] = np.repeat(np.array(levels) >> down << up, size[0] // len(levels))
    vf._plane(f, 1)[:] = (blue >> down << up) | (red >> down << up) << (16 if ten else 8)
    f.unmap()
    return f


def as_the_dub(transfer: str, bright: int, blue: int = 512, red: int = 512) -> np.ndarray:
    """The colour that ffmpeg makes of it."""
    source = f"color=s=64x64,format=yuv420p10,geq=lum={bright}:cb={blue}:cr={red},setparams=range=tv:color_trc={transfer}"
    out = run_capture(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", source, "-frames:v", "1",
                       "-vf", HDR_FILTER + "format=rgb24", "-f", "rawvideo", "-"])
    return np.frombuffer(out.stdout, np.uint8).reshape(64, 64, 3)[32, 32].astype(int)


def colour(image, x: float) -> QColor:
    return image.pixelColor(int(image.width() * x), image.height() // 2)


@needs_ffmpeg
@pytest.mark.parametrize("transfer, name", [(PQ, "smpte2084"), (HLG, "arib-std-b67")])
@pytest.mark.parametrize("brightest", [1000.0, 4000.0])     # the film's own: Qt darkens by it
def test_hdr_greys_are_those_of_the_dubs_picture(transfer, name, brightest):
    levels = [150, 300, 450, 600, 750, 900, 930, 940]
    image = vf.frame_image(frame(levels, transfer, brightest=brightest), 640, "ffmpeg")
    for i, level in enumerate(levels):
        shown, wanted = colour(image, (i + 0.5) / 8), as_the_dub(name, level)
        assert np.abs(np.array(shown.getRgb()[:3]) - wanted).max() <= 3, level


@needs_ffmpeg
@pytest.mark.parametrize("transfer, name", [(PQ, "smpte2084"), (HLG, "arib-std-b67")])
@pytest.mark.parametrize("bright, blue, red", [(400, 460, 600), (650, 420, 560), (700, 560, 440), (500, 640, 480)])
def test_hdr_colours_are_those_of_the_dubs_picture(transfer, name, bright, blue, red):
    shown = colour(vf.frame_image(frame([bright], transfer, blue, red), 640, "ffmpeg"), 0.5).getRgb()[:3]
    assert np.abs(np.array(shown) - as_the_dub(name, bright, blue, red)).max() <= 20     # Qt: 60 to 200


@needs_ffmpeg
def test_an_hdr_picture_from_the_processor_has_the_same_colours():
    """Without a graphics card that reads the video, the two colours come in a plane each."""
    form = QVideoFrameFormat(QSize(640, 64), QVideoFrameFormat.PixelFormat.Format_YUV420P10)
    form.setColorTransfer(PQ)
    f = QVideoFrame(form)
    assert f.map(QVideoFrame.MapMode.WriteOnly)
    for plane, level in enumerate((650, 420, 560)):
        vf._plane(f, plane)[:] = level
    f.unmap()
    shown = colour(vf.frame_image(f, 640, "ffmpeg"), 0.5)
    assert shown == colour(vf.frame_image(frame([650], PQ, 420, 560), 640, "ffmpeg"), 0.5)


@needs_ffmpeg
@pytest.mark.parametrize("angle", [90, 180, 270])
@pytest.mark.parametrize("mirrored", [False, True])
def test_an_hdr_video_of_a_phone_is_turned_like_qt_does(angle, mirrored):
    f = frame([100, 900], PQ, angle=angle, mirrored=mirrored)
    ours, qt = vf.frame_image(f, 1280, "ffmpeg"), f.toImage()
    assert ours.size() == qt.size()
    first = [im.pixelColor(im.width() // 8, im.height() // 8).green() for im in (ours, qt)]
    assert (first[0] < 100) == (first[1] < 100)             # the dark or the bright stripe


@pytest.mark.parametrize("wanted, width", [(1920, 1920), (1930, 3840), (1000, 1280)])
def test_a_large_picture_is_made_smaller_but_not_too_small(wanted, width):
    image = vf.frame_image(frame([200, 800], SDR, size=(3840, 2160)), wanted)
    whole = frame([200, 800], SDR, size=(3840, 2160)).toImage()
    assert (image.width(), image.height()) == (width, width * 9 // 16)
    for x in (0.25, 0.75):
        assert abs(colour(image, x).green() - colour(whole, x).green()) <= 2


def test_without_ffmpeg_or_if_it_fails_qt_converts():
    f = frame([500], PQ)
    assert colour(vf.frame_image(f, 1280), 0.5) == colour(f.toImage(), 0.5)
    vf._colours.cache_clear()
    assert colour(vf.frame_image(f, 1280, "no-such-ffmpeg"), 0.5) == colour(f.toImage(), 0.5)
