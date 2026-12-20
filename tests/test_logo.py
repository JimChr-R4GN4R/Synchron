"""Sharp icons: the running app, the Mac .app and the Windows .exe get every size they need."""
from __future__ import annotations

from pathlib import Path

import struct

import pytest
from PySide6.QtGui import QImage, QImageReader
from PySide6.QtWidgets import QApplication

from synchron.app import _app_icon

ROOT = Path(__file__).resolve().parents[1]
ICO_SIZES = {16, 24, 32, 48, 64, 128, 256}


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def ico_sizes(path):
    d = Path(path).read_bytes()
    n = struct.unpack("<H", d[4:6])[0]
    return {d[6 + 16 * i] or 256 for i in range(n)}


def icns_types(path):
    d, i, out = Path(path).read_bytes(), 8, set()
    while i < len(d):
        out.add(d[i:i + 4].decode())
        i += struct.unpack(">I", d[i + 4:i + 8])[0]
    return out


def ico_image(path, size):
    r = QImageReader(str(path))
    for _ in range(r.imageCount()):
        img = r.read()
        if img.width() == size:
            return img.convertToFormat(QImage.Format.Format_ARGB32)
        r.jumpToNextImage()
    raise AssertionError(f"no {size} px image")


def test_app_icon_has_small_and_dock_sizes(app):
    sizes = {s.width() for s in _app_icon().availableSizes()}
    assert ICO_SIZES <= sizes and 1024 in sizes          # was a single 16 px picture


def test_icon_files_have_every_size():
    png = QImage(str(ROOT / "logo.png"))
    assert (png.width(), png.height()) == (1024, 1024)
    assert ico_sizes(ROOT / "logo.ico") == ICO_SIZES
    assert ico_sizes(ROOT / "packaging" / "windows" / "logo.ico") == ICO_SIZES
    # ic10 = 512@2x (1024 px), ic14 = 256@2x, ic11 = 16@2x (32 px)
    assert {"ic10", "ic14", "ic11"} <= icns_types(ROOT / "packaging" / "mac" / "Synchron.icns")


def test_small_sizes_are_drawn_not_just_shrunk(app):
    # each ICO size is its own picture (drawn from the vector): rounded blue square with the white waves
    for s in (16, 32):
        im = ico_image(ROOT / "logo.ico", s)
        assert im.pixelColor(0, 0).alpha() < 200                     # rounded corner (not a full square)
        c = im.pixelColor(s // 6, s // 6)
        assert c.blue() > 200 and c.red() < 120                      # blue
        white = sum(1 for x in range(s) for y in range(s)
                    if min((c := im.pixelColor(x, y)).red(), c.green(), c.blue()) > 220)
        assert white >= s // 2                                       # the waves are there


def test_vector_source_is_in_the_repo():
    svg = (ROOT / "logo.svg").read_text(encoding="utf-8")
    assert svg.startswith("<svg") and svg.count("<path") == 2
