"""Where the video's and the dub's sound start: match the two, and keep them matched when the speed changes."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from synchron.i18n import tr

from .cuts import video_pos_of_src
from .widgets import Button, Switch, hint


def matching_offset_ms(video_start: float, dub_start: float, cuts: list[dict], tempo: float) -> float:
    """The offset that puts the dub's first sound on the video's."""
    return (video_start - video_pos_of_src(cuts, dub_start, 0.0, tempo)) * 1000.0


class StartLock:
    """Holds one point of the dub (``src``, seconds in its file) at the same video time.

    A new speed also moves the start of the dub's sound: at 5:00, 4% slower means 12 seconds later. The
    offset that undoes this comes from where the point was, so an offset set by hand moves the held place.
    """

    def __init__(self) -> None:
        self.src: float | None = None
        self.forget()

    def set(self, src: float | None) -> None:
        self.src = src
        self.forget()

    def forget(self) -> None:
        """Hold the point where the next ``follow`` finds it (after settings were loaded or undone)."""
        self._video: float | None = None
        self._tempo = 1.0

    def follow(self, offset_ms: float, tempo: float, cuts: list[dict]) -> float:
        """The offset to use now: another one than ``offset_ms`` only if the speed has changed."""
        if self.src is None:
            return offset_ms
        if self._video is not None and abs(tempo - self._tempo) > 1e-9:
            self._tempo = tempo
            return matching_offset_ms(self._video, self.src, cuts, tempo)
        now = video_pos_of_src(cuts, self.src, offset_ms, tempo)
        if self._video is None or abs(now - self._video) > 0.0001:      # not for the rounding of the offset field
            self._video = now
        self._tempo = tempo
        return offset_ms


def fmt_start(sec: float) -> str:
    cs = round(sec * 100)
    h, m, s = cs // 360000, cs // 6000 % 60, cs % 6000 / 100
    return f"{h}:{m:02d}:{s:05.2f}" if h else f"{m}:{s:05.2f}"


class StartsBox(QWidget):
    """The two first sounds, a button that matches them and the switch that keeps them so."""

    matchRequested = Signal()
    lockRequested = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.found: dict[str, float | None] = {}    # lane -> first sound (s), None: silent; missing: not read
        self.label = hint()
        self.match_btn = Button()
        self.match_btn.clicked.connect(self.matchRequested)
        self.lock = Switch()
        self.lock.toggled.connect(self.lockRequested)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        for w in (self.label, self.match_btn, self.lock):
            lay.addWidget(w)

    def set_found(self, lane: str, start: float | None) -> None:
        self.found[lane] = start
        self.refresh()

    def clear(self, lane: str) -> None:
        self.found.pop(lane, None)
        self.refresh()

    def set_locked(self, on: bool) -> None:
        """Show the lock without asking for it."""
        self.lock.blockSignals(True)
        self.lock.setChecked(on)
        self.lock.blockSignals(False)
        self.lock.show_state()
        self.refresh()

    def refresh(self) -> None:
        def text(lane: str) -> str:
            if lane not in self.found:
                return "—"
            start = self.found[lane]
            return tr("start.silent") if start is None else fmt_start(start)
        self.label.setText(tr("start.found", v=text("video"), d=text("dub")))
        self.match_btn.setText(tr("start.match"))
        self.match_btn.setToolTip(tr("start.match.tip"))
        self.lock.setText(tr("start.lock"))
        self.lock.setToolTip(tr("start.lock.tip"))
        dub = self.found.get("dub") is not None
        self.match_btn.setEnabled(dub and self.found.get("video") is not None)
        self.lock.setEnabled(dub or self.lock.isChecked())
