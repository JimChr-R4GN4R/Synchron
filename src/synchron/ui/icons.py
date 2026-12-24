"""The app's line icons, drawn in code (the packages ship without Qt's SVG module).

Each icon is on an 18 x 18 grid: M/L/C move, line and curve to; Z closes; E is an ellipse (centre, radii);
R a rounded rectangle (x, y, w, h, radius); A an arc and a an arc joined to the line before it (x, y, w, h,
start and sweep in degrees). A leading "fill" fills the shape too.
"""
from __future__ import annotations

import math
import re

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

GRID = 18
_SPEAKER = "M3 7 L3 11 L6 11 L10 14 L10 4 L6 7 Z "
ICONS = {
    "new": "M10 2 L4.5 2 L4.5 16 L13.5 16 L13.5 5.5 Z M10 2 L10 5.5 L13.5 5.5",
    "open": "M2 14.5 L2 4 L7 4 L9 6 L16 6 L16 14.5 Z",
    "save": "M3 3 L12.5 3 L15 5.5 L15 15 L3 15 Z M6 3 L6 7 L11 7 L11 3 M6 15 L6 10.5 L12 10.5 L12 15",
    "undo": "M6 4 L3 7 L6 10 M3 7 L10.5 7 a6.5 7 8 8 90 -180 L7 15",
    "redo": "M12 4 L15 7 L12 10 M15 7 L7.5 7 a3.5 7 8 8 90 180 L11 15",
    "down": "M4.5 7 L9 11.5 L13.5 7",
    "export": "M9 11.5 L9 2.5 M5.5 6 L9 2.5 L12.5 6 M3 11 L3 15.5 L15 15.5 L15 11",
    "moon": "M15 10.8 C8.8 13.2 4.8 8.2 7.4 3 C1.2 5 1.6 15.5 9.2 15.5 C12 15.5 14.2 13.6 15 10.8 Z",
    "sun": ("E9 9 3.2 3.2 M9 1.5 L9 2.8 M9 15.2 L9 16.5 M1.5 9 L2.8 9 M15.2 9 L16.5 9 M3.7 3.7 L4.6 4.6 "
            "M13.4 13.4 L14.3 14.3 M3.7 14.3 L4.6 13.4 M13.4 4.6 L14.3 3.7"),
    "help": "E9 9 7 7 M7 7.2 C7 4.4 11.1 4.5 11 7.2 C10.9 8.8 9 8.7 9 10.4 M9 12.8 L9 13",
    "film": "R2 3.5 14 11 2 M6 3.5 L6 14.5 M12 3.5 L12 14.5 M2 9 L6 9 M12 9 L16 9",
    "mic": "R6.5 2 5 8.5 2.5 A4 3.5 10 10 180 180 M9 13.5 L9 16",
    # in tick boxes; the stylesheet takes files: pixmap(name, white, 36).save("images/<name>.png")
    "check": "M4 9.5 L7.5 13 L14 5.5",
    "minus": "M4.5 9 L13.5 9",
    "play": "fill M6 4 L6 14 L14 9 Z",
    "pause": "fill M5.5 4.5 L7 4.5 L7 13.5 L5.5 13.5 Z M11 4.5 L12.5 4.5 L12.5 13.5 L11 13.5 Z",
    "volume": _SPEAKER + "A8 5.5 7 7 50 -100",
    "muted": _SPEAKER + "M12.5 7.2 L16 10.8 M16 7.2 L12.5 10.8",
}


def _path(spec: str) -> QPainterPath:
    path = QPainterPath()
    for op, args in re.findall(r"([MLCZERAa])([^MLCZERAa]*)", spec):
        n = [float(v) for v in args.split()]
        if op == "M":
            path.moveTo(*n)
        elif op == "L":
            path.lineTo(*n)
        elif op == "C":
            path.cubicTo(*n)
        elif op == "Z":
            path.closeSubpath()
        elif op == "E":
            path.addEllipse(QRectF(n[0] - n[2], n[1] - n[3], 2 * n[2], 2 * n[3]))
        elif op == "R":
            path.addRoundedRect(QRectF(*n[:4]), n[4], n[4])
        else:
            if op == "A":
                path.arcMoveTo(QRectF(*n[:4]), n[4])
            path.arcTo(QRectF(*n[:4]), n[4], n[5])
    return path


def pixmap(name: str, color: QColor, size: int = GRID, ratio: float = 1.0) -> QPixmap:
    spec = ICONS[name]
    side = math.ceil(size * ratio)
    pm = QPixmap(side, side)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(pm.width() / GRID, pm.height() / GRID)
    p.setPen(QPen(color, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    if spec.startswith("fill "):
        p.setBrush(color)
    p.drawPath(_path(spec.removeprefix("fill ")))
    p.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def icon(name: str, color: QColor, size: int = GRID) -> QIcon:
    """The icon in ``color`` (fainter when disabled), sharp on normal and high-density screens."""
    faint = QColor(color)
    faint.setAlphaF(0.35)
    out = QIcon()
    for ratio in (1, 1.25, 1.5, 2, 3):
        out.addPixmap(pixmap(name, color, size, ratio))
        out.addPixmap(pixmap(name, faint, size, ratio), QIcon.Mode.Disabled)
    return out
