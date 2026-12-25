"""The main video's picture as it is drawn next to the dub's: small enough to stay smooth in 4K, and HDR in the
colours of a normal screen.

Qt converts HDR by itself, but darker and flatter than ffmpeg does for the dub's picture, and wrong for bright strong
colours. So the colours are looked up in a table that ffmpeg makes.
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import numpy as np
from PySide6.QtCore import QSize
from PySide6.QtGui import QImage, QTransform
from PySide6.QtMultimedia import QVideoFrame, QVideoFrameFormat

from synchron.core.ffmpeg_utils import run_capture

log = logging.getLogger(__name__)

# HDR to the colours of a normal screen: else they look washed out. (setparams: some files name only the brightness
# curve, and zscale stops without the rest)
HDR_FILTER = ("setparams=color_primaries=bt2020:colorspace=bt2020nc,"
              "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=709,tonemap=mobius:desat=0,zscale=t=709:m=709:r=tv,")
_Pixels = QVideoFrameFormat.PixelFormat
# How the points of each plane are stored. A graphics card gives P010 or NV12, the processor YUV420P10
_KINDS = {_Pixels.Format_P010: (np.uint16, np.uint32), _Pixels.Format_NV12: (np.uint8, np.uint16),
          _Pixels.Format_YUV420P10: (np.uint16, np.uint16, np.uint16)}
_HDR_LAYOUTS = (_Pixels.Format_P010, _Pixels.Format_YUV420P10)
_SMALL_LAYOUTS = (_Pixels.Format_P010, _Pixels.Format_NV12)
_CURVES = {QVideoFrameFormat.ColorTransfer.ColorTransfer_ST2084: "smpte2084",       # as ffmpeg calls them
           QVideoFrameFormat.ColorTransfer.ColorTransfer_STD_B67: "arib-std-b67"}
# The table has every 4th brightness and every 8th value of the two colours, out of 1024
_BRIGHT_BITS, _COLOUR_BITS = 8, 7
_THREADS = 4                    # numpy lets them work at the same time
_pool = ThreadPoolExecutor(_THREADS, "picture")


def frame_image(frame: QVideoFrame, width: int, ffmpeg: str = "") -> QImage:
    """``frame`` as a picture at least ``width`` pixels wide, if the video is. ``ffmpeg``: for the colours of HDR."""
    form = frame.surfaceFormat()
    if form.viewport().size() != form.frameSize():
        return frame.toImage()
    step = max(1, form.frameWidth() // max(1, width))
    colours = None
    if form.pixelFormat() in _HDR_LAYOUTS and form.colorTransfer() in _CURVES and ffmpeg:
        full_range = form.colorRange() == QVideoFrameFormat.ColorRange.ColorRange_Full
        colours = _colours(ffmpeg, _CURVES[form.colorTransfer()], full_range)
    if colours is None and (step == 1 or form.pixelFormat() not in _SMALL_LAYOUTS) \
            or not frame.map(QVideoFrame.MapMode.ReadOnly):
        return frame.toImage()
    try:
        # every step-th point of the brightness, and of the colours, which have half the rows and columns
        w, h = (n // step // 2 * 2 for n in (form.frameWidth(), form.frameHeight()))
        bright = _plane(frame, 0)[::step, ::step][:h, :w]
        colour = _plane(frame, 1)[::step, ::step][:h // 2, :w // 2]
        if form.pixelFormat() == _Pixels.Format_YUV420P10:              # to the layout of P010
            second = _plane(frame, 2)[::step, ::step][:h // 2, :w // 2]
            bright, colour = bright << 6, second.astype(np.uint32) << 22 | colour.astype(np.uint32) << 6
        if colours is None:
            return _small(frame, bright, colour)
        return _turned(form, _looked_up(colours, bright, colour))
    finally:
        frame.unmap()


def _plane(frame: QVideoFrame, plane: int) -> np.ndarray:
    """Rows of points: the brightness (plane 0), or the colours: both values as one number, or in a plane each."""
    line = frame.bytesPerLine(plane)
    data = np.frombuffer(frame.bits(plane), np.uint8)
    rows = data[:len(data) // line * line].reshape(-1, line)
    kind = np.dtype(_KINDS[frame.surfaceFormat().pixelFormat()][plane])
    return rows[:, :line // kind.itemsize * kind.itemsize].view(kind)


def _small(frame: QVideoFrame, bright: np.ndarray, colour: np.ndarray) -> QImage:
    """These points of ``frame``, converted by Qt."""
    form = QVideoFrameFormat(frame.surfaceFormat())
    form.setFrameSize(QSize(bright.shape[1], bright.shape[0]))
    small = QVideoFrame(form)
    if not small.map(QVideoFrame.MapMode.WriteOnly):
        return frame.toImage()
    for plane, points in enumerate((bright, colour)):
        _plane(small, plane)[:points.shape[0], :points.shape[1]] = points
    small.unmap()
    return small.toImage()


# ---------------------------------------------------------------- HDR
def _looked_up(colours: np.ndarray, bright: np.ndarray, colour: np.ndarray) -> QImage:
    h, w = bright.shape
    image = QImage(w, h, QImage.Format.Format_RGB32)
    out = np.frombuffer(image.bits(), np.uint32).reshape(h, -1)

    def strip(rows: slice) -> None:
        # P010 keeps the 10 bits at the top of each 16: the second colour | the first | the brightness
        c = colour[rows.start // 2:rows.stop // 2]
        first = c >> (16 - _COLOUR_BITS) & (1 << _COLOUR_BITS) - 1
        c = (c >> (32 - _COLOUR_BITS) << _COLOUR_BITS | first) << _BRIGHT_BITS
        at = np.empty((rows.stop - rows.start, w), np.uint32)
        at[::2, ::2] = at[::2, 1::2] = c
        at[1::2] = at[::2]
        at |= bright[rows] >> (16 - _BRIGHT_BITS)
        out[rows, :w] = colours[at]
    edges = [h * i // _THREADS // 2 * 2 for i in range(_THREADS + 1)]
    list(_pool.map(strip, map(slice, edges, edges[1:])))
    return image


def _turned(form: QVideoFrameFormat, image: QImage) -> QImage:
    """A phone's video is stored on its side, with a note to turn it."""
    turn = QTransform()
    if form.isMirrored():
        turn.scale(-1, 1)
    turn.rotate(form.rotation().value)              # done before the mirroring, like Qt
    return image if turn.isIdentity() else image.transformed(turn)


@lru_cache(maxsize=2)
def _colours(ffmpeg: str, curve: str, full_range: bool) -> np.ndarray | None:
    """The colour on a normal screen (as in QImage) for each brightness and colour; None if ffmpeg can't make them."""
    n, m = 1 << _BRIGHT_BITS, 1 << _COLOUR_BITS
    bright = np.arange(0, 1024, 1024 // n, np.uint16)                       # black stays black
    colour = np.arange(1024 // m // 2, 1024, 1024 // m, np.uint16)          # the middle of each step
    colour[m // 2] = 512                                                    # and grey stays grey
    w, h = n * 8, m * m // 8
    planes = [np.broadcast_to(p, (m, m, n)).reshape(h, w) for p in (bright, colour[:, None], colour[:, None, None])]
    try:
        out = run_capture([ffmpeg, "-v", "error", "-f", "rawvideo", "-pix_fmt", "yuv444p10le", "-s", f"{w}x{h}",
                           "-i", "-", "-vf", f"setparams=range={'pc' if full_range else 'tv'}:color_trc={curve},"
                           f"{HDR_FILTER}format=bgra", "-f", "rawvideo", "-"], input=b"".join(p.tobytes() for p in planes))
        if out.returncode or len(out.stdout) != w * h * 4:
            raise RuntimeError(out.stderr.decode("utf-8", "replace")[-300:])
    except (OSError, RuntimeError) as exc:
        log.warning("HDR is shown as Qt converts it: %s", exc)
        return None
    return np.frombuffer(out.stdout, np.uint32)
