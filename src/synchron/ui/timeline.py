"""Timeline behaviour for the original waveform canvas.

* click anywhere (no drag)        -> move the playhead there (play continues from there)
* drag in the upper (video) lane  -> scrub the playhead
* drag in the lower (dub) lane    -> change the offset (original behaviour)
* Option/Alt + drag in the dub lane after a cut -> change that cut's gap
* Shift + wheel / horizontal scroll (trackpad) -> pan left / right
* wheel                           -> zoom (original behaviour)
* double-click                    -> same as a click (zoom reset only via the Reset button)
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt

CLICK_PX = 4  # movement below this counts as a click, not a drag


class TimelineFilter(QObject):
    def __init__(self, canvas, on_seek, parent=None, cut_drag=None):
        super().__init__(parent or canvas)
        self.c = canvas
        self.on_seek = on_seek
        self.cut_drag = cut_drag  # (begin(sec) -> bool, move(delta_sec)) for Option/Alt + drag
        self._cut_mode = False
        self._press = None       # (x, y) of the press
        self._scrub = False      # dragging in the video lane
        self._moved = False
        self.offset_locked = False  # when True, dragging the dub lane scrubs instead of moving the offset
        canvas.setMouseTracking(True)

    def _sec(self, x: float) -> float:
        sec = self.c._x_to_sec(x)
        return max(0.0, min(sec, self.c.timeline() or sec))

    def _in_video_lane(self, y: float) -> bool:
        return y < self.c.height() / 2

    def eventFilter(self, obj, e):  # noqa: N802 (Qt name)
        t = e.type()
        if t == QEvent.Type.MouseButtonPress and e.button() == Qt.MouseButton.LeftButton:
            p = e.position()
            self._press = (p.x(), p.y())
            self._moved = False
            self._cut_mode = False
            alt = bool(e.modifiers() & Qt.KeyboardModifier.AltModifier)
            if alt and self.cut_drag and not self._in_video_lane(p.y()) and self.cut_drag[0](self._sec(p.x())):
                self._cut_mode = True
                self._scrub = False
                return True
            self._scrub = self._in_video_lane(p.y()) or self.offset_locked
            if self._scrub:
                self.on_seek(self._sec(p.x()))
                return True  # do not start an offset drag in the video lane
            return False  # dub lane: let the original start its offset drag
        if t == QEvent.Type.MouseMove and self._press is not None:
            p = e.position()
            if abs(p.x() - self._press[0]) > CLICK_PX:
                self._moved = True
            if self._cut_mode:
                self.cut_drag[1](self.c._dx_to_sec(p.x() - self._press[0]))
                return True
            if self._scrub:
                self.on_seek(self._sec(p.x()))
                return True
            return False
        if t == QEvent.Type.MouseButtonRelease and e.button() == Qt.MouseButton.LeftButton and self._press:
            p = e.position()
            was_scrub, moved, was_cut = self._scrub, self._moved, self._cut_mode
            self._press, self._scrub, self._moved, self._cut_mode = None, False, False, False
            if was_cut:
                return True
            if was_scrub:
                self.on_seek(self._sec(p.x()))
                return True
            if not moved:
                self.on_seek(self._sec(p.x()))  # a click on the dub lane also moves the playhead
            return False
        if t == QEvent.Type.MouseButtonDblClick:
            # no double-click action on the timeline: treat it as a plain click (no zoom reset)
            if e.button() == Qt.MouseButton.LeftButton:
                self.on_seek(self._sec(e.position().x()))
            return True
        if t == QEvent.Type.Wheel:
            d = e.angleDelta()
            dx, dy = d.x(), d.y()
            shift = bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            # macOS turns Shift+wheel into a horizontal scroll; trackpads scroll sideways natively
            if shift or abs(dx) > abs(dy):
                delta = dx if abs(dx) >= abs(dy) else dy
                if delta:
                    step = -delta / 120.0 * self.c.visible_len() * 0.15
                    self.c.set_view_start(self.c.view_start() + step)
                e.accept()
                return True
            return False  # vertical wheel: original zoom
        return False

    def follow(self, sec: float) -> None:
        """Keep the playhead in view while playing."""
        start, length = self.c.view_start(), self.c.visible_len()
        if length <= 0:
            return
        if sec < start or sec > start + length:
            self.c.set_view_start(max(0.0, sec - length * 0.05))
