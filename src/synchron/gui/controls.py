"""Sync & export control panel."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QCursor, QFont
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QToolTip, QVBoxLayout, QWidget,
)

from synchron.core import sync_engine
from synchron.models import STANDARD_FPS, ExportSettings, SyncSettings


def _info_btn(tooltip: str) -> QPushButton:
    """Small '?' button that shows an explanatory tooltip on click."""
    b = QPushButton("?")
    b.setFixedSize(18, 18)
    b.setFlat(True)
    b.setStyleSheet(
        "QPushButton { border: 1px solid #666; border-radius: 9px; "
        "color: #aaa; font-size: 10px; font-weight: bold; }"
        "QPushButton:hover { color: #fff; border-color: #aaa; }"
    )
    b.setToolTip(tooltip)
    b.clicked.connect(lambda: QToolTip.showText(QCursor.pos(), tooltip, b))
    return b


def _group_header(title: str, tooltip: str) -> tuple[QGroupBox, QHBoxLayout]:
    """QGroupBox with no built-in title + a header row (title label + ? button)."""
    g = QGroupBox()
    hdr = QHBoxLayout()
    lbl = QLabel(f"<b>{title}</b>")
    hdr.addWidget(lbl)
    hdr.addWidget(_info_btn(tooltip))
    hdr.addStretch(1)
    return g, hdr


def _fps_combo(value: float) -> QComboBox:
    c = QComboBox()
    for f in STANDARD_FPS:
        c.addItem(f"{f:g}", f)
    idx = c.findData(value)
    c.setCurrentIndex(idx if idx >= 0 else 2)
    c.setEditable(True)
    return c


class ControlPanel(QWidget):
    """Edits sync/export settings; emits ``settingsChanged`` on any change."""

    settingsChanged = Signal()
    offsetChanged = Signal(float)   # ms (for live preview/waveform)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()
        self._connect()

    # -- construction --------------------------------------------------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.addWidget(self._plan_summary())
        root.addWidget(self._offset_group())
        root.addWidget(self._fps_group())
        root.addWidget(self._stretch_group())
        root.addWidget(self._export_group())
        root.addStretch(1)

    def _plan_summary(self) -> QGroupBox:
        g, hdr = _group_header("Sync Plan (live)",
            "Live preview of what will be applied at export:\n"
            "offset in ms and frames, combined tempo multiplier,\n"
            "and how far the dub's tail drifts from its original position.")
        self._summary_offset = QLabel("Offset:  0.0 ms  (0 frames @ 25 fps)")
        self._summary_fps    = QLabel("FPS conv:  off")
        self._summary_str    = QLabel("Stretch:  off")
        self._summary_tempo  = QLabel("Combined tempo:  1.0000×")
        bold = QFont()
        bold.setBold(True)
        self._summary_tempo.setFont(bold)
        v = QVBoxLayout(g)
        v.addLayout(hdr)
        for lbl in (self._summary_offset, self._summary_fps,
                    self._summary_str, self._summary_tempo):
            v.addWidget(lbl)
        return g

    def _offset_group(self) -> QGroupBox:
        g, hdr = _group_header("Manual Offset",
            "Shifts the dub track in time relative to the video.\n"
            "Positive = dub starts later (delayed).\n"
            "Negative = dub starts earlier (advanced).\n\n"
            "Use ±100 ms / ±1000 ms for coarse jumps,\n"
            "frame buttons for single-frame precision.")
        self.offset_spin = QDoubleSpinBox()
        self.offset_spin.setRange(-600_000, 600_000)
        self.offset_spin.setDecimals(1)
        self.offset_spin.setSuffix(" ms")
        self.offset_spin.setSingleStep(1.0)

        nudges = QHBoxLayout()
        for label, delta in (("-1000", -1000), ("-100", -100), ("+100", 100), ("+1000", 1000)):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, d=delta: self._nudge(d))
            nudges.addWidget(b)

        frame_row = QHBoxLayout()
        self.frame_back = QPushButton("◀ frame")
        self.frame_fwd = QPushButton("frame ▶")
        self.frame_back.clicked.connect(lambda: self._nudge_frame(-1))
        self.frame_fwd.clicked.connect(lambda: self._nudge_frame(1))
        frame_row.addWidget(self.frame_back)
        frame_row.addWidget(self.frame_fwd)

        form = QFormLayout(g)
        form.addRow(hdr)
        form.addRow("Offset", self.offset_spin)
        form.addRow(nudges)
        form.addRow(frame_row)
        return g

    def _fps_group(self) -> QGroupBox:
        outer = QGroupBox()
        self.fps_group = QCheckBox("FPS Conversion")
        self.fps_group.setChecked(False)
        tip = _info_btn(
            "Corrects drift when the dub was recorded for a different frame rate.\n"
            "Common case: PAL TV dub (25 fps) on a film (23.976 fps).\n\n"
            "Set 'Audio authored @' to the dub's original frame rate\n"
            "and 'Video @' to the video's frame rate.\n"
            "The app calculates tempo = video_fps / audio_fps automatically.")
        hdr = QHBoxLayout()
        hdr.addWidget(self.fps_group)
        hdr.addWidget(tip)
        hdr.addStretch(1)
        self.audio_fps = _fps_combo(25.0)
        self.video_fps = _fps_combo(25.0)
        self.fps_info = QLabel("tempo: 1.000")
        content = QWidget()
        content.setEnabled(False)
        self.fps_group.toggled.connect(content.setEnabled)
        form = QFormLayout(content)
        form.addRow("Audio authored @", self.audio_fps)
        form.addRow("Video @", self.video_fps)
        form.addRow(self.fps_info)
        v = QVBoxLayout(outer)
        v.addLayout(hdr)
        v.addWidget(content)
        return outer

    def _stretch_group(self) -> QGroupBox:
        outer = QGroupBox()
        self.stretch_group = QCheckBox("Time-Stretch")
        self.stretch_group.setChecked(False)
        tip = _info_btn(
            "Manually speed up or slow down the dub.\n"
            "Factor > 1 = faster / shorter.\n"
            "Factor < 1 = slower / longer.\n\n"
            "When 'Preserve pitch' is on, the export uses Rubberband\n"
            "(or FFmpeg atempo) so the voice doesn't chipmunk/deepen.\n"
            "The preview may shift pitch slightly — export is always correct.")
        hdr = QHBoxLayout()
        hdr.addWidget(self.stretch_group)
        hdr.addWidget(tip)
        hdr.addStretch(1)
        self.stretch_factor = QDoubleSpinBox()
        self.stretch_factor.setRange(0.25, 4.0)
        self.stretch_factor.setDecimals(4)
        self.stretch_factor.setSingleStep(0.001)
        self.stretch_factor.setValue(1.0)
        self.preserve_pitch = QCheckBox("Preserve pitch")
        self.preserve_pitch.setChecked(True)
        content = QWidget()
        content.setEnabled(False)
        self.stretch_group.toggled.connect(content.setEnabled)
        form = QFormLayout(content)
        form.addRow("Tempo factor", self.stretch_factor)
        form.addRow(self.preserve_pitch)
        v = QVBoxLayout(outer)
        v.addLayout(hdr)
        v.addWidget(content)
        return outer

    def _export_group(self) -> QGroupBox:
        g, hdr = _group_header("Export",
            "Container: MP4 (most compatible) or MKV (archival, more codecs).\n\n"
            "Keep original audio: adds the video's original audio as a\n"
            "non-default 2nd track — switch tracks in your media player.\n\n"
            "Transcode video: re-encode the video stream (slow). Leave off\n"
            "to stream-copy it (fast, lossless). HW accel only applies here.\n\n"
            "Audio bitrate: quality of the output AAC track (192k = transparent).")
        self.container = QComboBox()
        self.container.addItems(["mp4", "mkv"])
        self.keep_original = QCheckBox("Keep original audio as 2nd track")
        self.transcode = QCheckBox("Transcode video (enable HW accel)")
        self.hwaccel = QComboBox()
        self.hwaccel.addItems(["auto", "none", "nvenc", "qsv", "videotoolbox", "amf"])
        self.bitrate = QLineEdit("192k")
        form = QFormLayout(g)
        form.addRow(hdr)
        form.addRow("Container", self.container)
        form.addRow(self.keep_original)
        form.addRow(self.transcode)
        form.addRow("HW accel", self.hwaccel)
        form.addRow("Audio bitrate", self.bitrate)
        return g

    # -- signals -------------------------------------------------------------
    def _connect(self) -> None:
        self.offset_spin.valueChanged.connect(self._on_offset)
        for w in (self.audio_fps, self.video_fps):
            w.currentTextChanged.connect(self._on_change)
        self.stretch_factor.valueChanged.connect(self._on_change)
        for cb in (self.fps_group, self.stretch_group, self.preserve_pitch,
                   self.keep_original, self.transcode):
            cb.toggled.connect(self._on_change)
        self.container.currentTextChanged.connect(self._on_change)
        self.hwaccel.currentTextChanged.connect(self._on_change)
        self.bitrate.textChanged.connect(self._on_change)

    def _on_offset(self, value: float) -> None:
        self.offsetChanged.emit(value)
        self._on_change()  # summary re-renders immediately on every spin step

    def _on_change(self) -> None:
        try:
            vid_fps = self._fps(self.video_fps)
            off_ms  = self.offset_spin.value()
            off_fr  = sync_engine.ms_to_frames(off_ms, vid_fps) if vid_fps else 0.0
            self._summary_offset.setText(
                f"Offset:  {off_ms:+.1f} ms  ({off_fr:+.2f} frames @ {vid_fps:g} fps)")

            t = 1.0
            if self.fps_group.isChecked():
                a_fps = self._fps(self.audio_fps)
                fps_t = sync_engine.fps_tempo(a_fps, vid_fps)
                t *= fps_t
                pct = (fps_t - 1.0) * 100
                self._summary_fps.setText(
                    f"FPS conv:  {a_fps:g} → {vid_fps:g} fps  (tempo {fps_t:.4f}×,  {pct:+.2f}%)")
            else:
                self._summary_fps.setText("FPS conv:  off")

            if self.stretch_group.isChecked():
                sf = self.stretch_factor.value()
                t *= sf
                self._summary_str.setText(
                    f"Stretch:  {sf:.4f}×  ({'preserve pitch' if self.preserve_pitch.isChecked() else 'pitch shifts'})")
            else:
                self._summary_str.setText("Stretch:  off")

            pct_total = (t - 1.0) * 100
            self._summary_tempo.setText(
                f"Combined tempo:  {t:.4f}×   ({pct_total:+.2f}%  —  "
                + ("faster" if t > 1 else "slower" if t < 1 else "unchanged") + ")")
            self.fps_info.setText(f"tempo: {t:.4f}")
        except (ValueError, ZeroDivisionError):
            self._summary_fps.setText("FPS conv:  — (invalid fps)")
            self.fps_info.setText("tempo: —")
        self.settingsChanged.emit()

    # -- nudges --------------------------------------------------------------
    def _nudge(self, delta_ms: float) -> None:
        self.offset_spin.setValue(self.offset_spin.value() + delta_ms)

    def _nudge_frame(self, frames: int) -> None:
        fps = self._fps(self.video_fps)
        self.offset_spin.setValue(self.offset_spin.value() + sync_engine.frames_to_ms(frames, fps))

    @staticmethod
    def _fps(combo: QComboBox) -> float:
        try:
            return float(combo.currentText())
        except ValueError:
            return float(combo.currentData() or 25.0)

    # -- model bridge --------------------------------------------------------
    def set_video_fps(self, fps: float) -> None:
        self.video_fps.setEditText(f"{fps:g}")

    def sync_settings(self) -> SyncSettings:
        return SyncSettings(
            offset_ms=self.offset_spin.value(),
            video_fps=self._fps(self.video_fps),
            audio_fps=self._fps(self.audio_fps),
            enable_fps_conversion=self.fps_group.isChecked(),
            enable_time_stretch=self.stretch_group.isChecked(),
            stretch_factor=self.stretch_factor.value(),
            preserve_pitch=self.preserve_pitch.isChecked(),
        )

    def export_settings(self) -> ExportSettings:
        return ExportSettings(
            container=self.container.currentText(),
            audio_bitrate=self.bitrate.text() or "192k",
            keep_original_audio=self.keep_original.isChecked(),
            transcode_video=self.transcode.isChecked(),
            hwaccel=self.hwaccel.currentText(),
        )

    def load_settings(self, sync: SyncSettings, export: ExportSettings) -> None:
        self.blockSignals(True)
        self.offset_spin.setValue(sync.offset_ms)
        self.set_video_fps(sync.video_fps)
        self.audio_fps.setEditText(f"{sync.audio_fps:g}")
        self.fps_group.setChecked(sync.enable_fps_conversion)
        self.stretch_group.setChecked(sync.enable_time_stretch)
        self.stretch_factor.setValue(sync.stretch_factor)
        self.preserve_pitch.setChecked(sync.preserve_pitch)
        self.container.setCurrentText(export.container)
        self.bitrate.setText(export.audio_bitrate)
        self.keep_original.setChecked(export.keep_original_audio)
        self.transcode.setChecked(export.transcode_video)
        self.hwaccel.setCurrentText(export.hwaccel)
        self.blockSignals(False)
        self._on_change()
