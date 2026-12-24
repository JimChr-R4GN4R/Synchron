"""Compare the scenes of the video and of a dub that is a video too: the job, its box and what applying it sets."""
from __future__ import annotations

import logging
from dataclasses import replace

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QProgressBar, QVBoxLayout

from synchron.core.scene_match import NoMatch, SceneMatch, compare_scenes, fps_pair
from synchron.i18n import tr
from synchron.models import SyncSettings

from .dub_picture import Hold
from .player import fmt_pos
from .widgets import Button

log = logging.getLogger(__name__)

_PAST_CUT_S = 0.3           # look this much after a difference starts: its place is known to 0.1 s


def matched_settings(sync: SyncSettings, match: SceneMatch, video_fps: float) -> SyncSettings:
    """``sync`` with the speed, offset and cuts that ``match`` found. They belong together, so they replace
    the ones that were there."""
    pair = fps_pair(match.tempo, video_fps)
    plain = pair is None and abs(match.tempo - 1) >= 1e-4       # a speed no fps difference explains
    video, dub = pair or (sync.video_fps, sync.audio_fps)
    return replace(sync, offset_ms=round(match.offset_ms, 1), cuts=match.cuts(), locked_start=None,
                   enable_fps_conversion=pair is not None, video_fps=video, audio_fps=dub,
                   enable_time_stretch=plain, stretch_factor=match.tempo if plain else 1.0)


def result_lines(match: SceneMatch) -> list[tuple[Hold, str]]:
    """[(what to show, text)] for the list of results, in video order. Both pictures go straight on from the
    difference, so one shows the scene that the other lacks."""
    out = []
    for d in match.differences:
        key = "scene.only_video" if d.gap_s > 0 else "scene.only_dub"
        out.append((Hold(d.video_s, d.dub_s, match.tempo, abs(d.gap_s)),
                    tr(key, at=fmt_pos(d.video_s), d=abs(d.gap_s))))
    for ln in match.other_speed:
        out.append((Hold(ln.first, ln.dub_at(ln.first), ln.tempo, ln.last - ln.first),
                    tr("scene.other_speed", a=fmt_pos(ln.first), b=fmt_pos(ln.last),
                       pct=(ln.tempo / match.tempo - 1) * 100)))
    return sorted(out, key=lambda x: x[0].video_s)


def look_at(hold: Hold) -> float:
    """The video second to show for a result."""
    return hold.video_s + min(_PAST_CUT_S, hold.length / 2)


class SceneMatchWorker(QThread):
    """Reads and compares the two videos in the background."""
    progress = Signal(float)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, ffmpeg: str, video: str, dub: str, video_s: float, dub_s: float, dub_delay: float):
        super().__init__()
        self.args = (ffmpeg, video, dub, video_s, dub_s, dub_delay)
        self._cancelled = False

    def run(self) -> None:
        try:
            match = compare_scenes(*self.args, on_progress=self.progress.emit, cancelled=lambda: self._cancelled)
        except NoMatch:
            if not self._cancelled:
                self.failed.emit(tr("scene.no_match"))
        except Exception as exc:  # noqa: BLE001
            if not self._cancelled:
                log.exception("Comparing the scenes failed")
                self.failed.emit(str(exc)[:400])
        else:
            if not self._cancelled:
                self.done.emit(match)

    def stop(self) -> None:
        self._cancelled = True


class SceneBox(QFrame):
    """Progress, then the differences found, with a button that applies them."""
    showRequested = Signal(object)      # a Hold
    applyRequested = Signal(object)
    runningChanged = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("Suggest")
        self.match: SceneMatch | None = None
        self._worker: SceneMatchWorker | None = None
        self._percent = 0
        self._error = ""
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.list = QListWidget()
        self.list.setMaximumHeight(170)
        for chosen in (self.list.itemClicked, self.list.itemActivated):     # mouse, Enter
            chosen.connect(lambda it: self.showRequested.emit(it.data(Qt.ItemDataRole.UserRole)))
        self.close_btn = Button()
        self.close_btn.clicked.connect(self.clear)
        self.apply_btn = Button()
        self.apply_btn.clicked.connect(self._apply)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.close_btn)
        row.addWidget(self.apply_btn)
        lay = QVBoxLayout(self)
        for w in (self.label, self.bar, self.list):
            lay.addWidget(w)
        lay.addLayout(row)
        self.setVisible(False)
        self.refresh()

    def watch(self, worker: SceneMatchWorker) -> None:
        """Show the progress and the result of ``worker``; an earlier one is ignored from now on."""
        self.clear()
        self._worker = worker
        # bound methods: they run in the window's thread
        worker.progress.connect(self._on_progress)
        worker.done.connect(self._on_done)
        worker.failed.connect(self._on_failed)
        self._percent = 0
        self.setVisible(True)
        self.runningChanged.emit(True)
        self.refresh()

    def clear(self) -> None:
        """Stop and forget everything (cancelled, or another file was chosen)."""
        if self._worker is not None:
            self._worker.stop()
            self._worker = None
            self.runningChanged.emit(False)
        self.match, self._error = None, ""
        self.setVisible(False)

    def _on_progress(self, f: float) -> None:
        if self.sender() is self._worker:
            self._percent = int(f * 100)
            self.bar.setValue(self._percent)
            self.label.setText(tr("scene.comparing", p=self._percent))

    def _on_done(self, match: SceneMatch) -> None:
        if self.sender() is self._worker:
            self._finish(match, "")

    def _on_failed(self, error: str) -> None:
        if self.sender() is self._worker:
            self._finish(None, error)

    def _finish(self, match: SceneMatch | None, error: str) -> None:
        self._worker = None
        self.match, self._error = match, error
        self.runningChanged.emit(False)
        self.refresh()

    def _apply(self) -> None:
        match = self.match
        self.clear()
        if match is not None:
            self.applyRequested.emit(match)

    def refresh(self) -> None:
        running, m = self._worker is not None, self.match
        self.bar.setVisible(running)
        self.bar.setValue(self._percent)
        self.apply_btn.setVisible(m is not None)
        self.apply_btn.setText(tr("scene.apply"))
        self.apply_btn.setToolTip(tr("scene.apply.tip"))
        self.close_btn.setText(tr("cut.cancel") if running or m else "OK")
        self.list.clear()
        for hold, text in result_lines(m) if m else []:
            it = QListWidgetItem(text)
            it.setData(Qt.ItemDataRole.UserRole, hold)
            self.list.addItem(it)
        self.list.setVisible(self.list.count() > 0)
        if running:
            self.label.setText(tr("scene.comparing", p=self._percent))
        elif m:
            text = tr("scene.found", n=len(m.differences), speed=m.tempo * 100, off=m.offset_ms / 1000)
            self.label.setText(text + (" " + tr("scene.other_speed.note") if m.other_speed else ""))
        else:
            self.label.setText(self._error)
