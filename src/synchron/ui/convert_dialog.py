"""Tools → Batch audio conversion: the window and the thread that converts the files one by one."""
from __future__ import annotations

import dataclasses
import json
import logging
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt, QThread, Signal
from PySide6.QtWidgets import (QDialog, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QMessageBox, QProgressBar, QRadioButton, QStyledItemDelegate,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from synchron.core import codecs, convert
from synchron.core.ffmpeg_utils import FFmpegError, encoder_failed
from synchron.core.video_processor import Exporter, when_complete
from synchron.i18n import IS_MAC, IS_WIN, tr

from .style import color
from .widgets import Button, ComboBox, Section, Switch, hint

log = logging.getLogger(__name__)
_KEY = "convert"


def last_choice(settings: QSettings) -> convert.ConvertSettings:
    """What was chosen at the last conversion."""
    try:
        saved = json.loads(str(settings.value(_KEY, "{}")))
        s = convert.ConvertSettings(**{f.name: saved[f.name] for f in dataclasses.fields(convert.ConvertSettings)
                                       if f.name in saved})
    except (ValueError, TypeError):        # damaged: start again
        s = convert.ConvertSettings()
    return s if Path(s.out_dir).is_dir() else dataclasses.replace(s, out_dir="")      # e.g. a disk that is not there


def remember_choice(settings: QSettings, s: convert.ConvertSettings) -> None:
    settings.setValue(_KEY, json.dumps(dataclasses.asdict(s)))


class ConvertWorker(QThread):
    progress = Signal(int, float)          # row, 0..1
    finished_file = Signal(int, str)       # row, "" = done, else the error

    def __init__(self, tools, jobs: list[tuple[int, convert.Media]], settings: convert.ConvertSettings):
        super().__init__()
        self._ffmpeg, self._jobs, self._settings = tools.ffmpeg, jobs, settings
        self._exporter = Exporter(tools)     # runs ffmpeg with progress, and can stop it
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True
        self._exporter.cancel()

    def run(self) -> None:
        for row, m in self._jobs:
            self.progress.emit(row, 0.0)
            s = self._settings
            out = convert.output_path(m, s, convert.plan(m, s)[1])
            c = codecs.BY_KEY[s.codec]
            fallback = "alac" if c.key == "alac-at" else "aac-forced"   # if an Apple / Windows encoder refuses
            try:
                with when_complete(out, replace=False) as new:
                    for key in (s.codec, fallback):
                        try:
                            cmd = convert.command(self._ffmpeg, m, dataclasses.replace(s, codec=key), new)
                            self._exporter._run_with_progress(cmd, lambda f, r=row: self.progress.emit(r, f),
                                                              m.duration, m.size if s.with_picture else 0)
                            break                                # size: the picture is copied
                        except FFmpegError as exc:
                            if (key == fallback or not (c.apple or c.windows)
                                    or not encoder_failed(exc.details, (c.encoder,))):
                                raise
                self.finished_file.emit(row, "")
            except Exception as exc:  # noqa: BLE001
                if self._stopped:
                    return
                log.exception("Conversion failed: %s", m.path)
                self.finished_file.emit(row, str(exc))


class FileDelegate(QStyledItemDelegate):
    """A file's name and, under it, what will happen (``Qt.UserRole``): both shortened to fit."""

    def initStyleOption(self, option, index) -> None:  # noqa: N802
        super().initStyleOption(option, index)
        option.text = ""                       # the background only: paint() writes the two lines

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        return QSize(200, 2 * option.fontMetrics.height() + 14)

    def paint(self, p, option, index) -> None:
        super().paint(p, option, index)
        r, h = option.rect.adjusted(8, 6, -8, -6), option.fontMetrics.height()
        for i, (role, tone, elide) in enumerate(((Qt.ItemDataRole.DisplayRole, "text", Qt.TextElideMode.ElideMiddle),
                                                 (Qt.ItemDataRole.UserRole, "muted", Qt.TextElideMode.ElideRight))):
            p.setPen(color(tone))
            p.drawText(r.x(), r.y() + i * (h + 2), r.width(), h, Qt.AlignmentFlag.AlignVCenter,
                       option.fontMetrics.elidedText(index.data(role) or "", elide, r.width()))


class ConvertDialog(QDialog):
    def __init__(self, parent, tools, langs: tuple[str, ...], media_ext: str, settings: QSettings) -> None:
        super().__init__(parent)
        self._tr: list[tuple] = []
        self._t(self, "conv.title", "setWindowTitle")
        self.resize(900, 700)
        self._tools, self._ext, self._settings = tools, media_ext, settings
        self._media: list[convert.Media] = []
        self._made: dict[str, convert.ConvertSettings] = {}      # file -> the settings it was converted with
        self._worker: ConvertWorker | None = None

        self.files = QTreeWidget()
        self.files.setColumnCount(2)
        self.files.setRootIsDecorated(False)
        self.files.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        self.files.setItemDelegateForColumn(0, FileDelegate(self.files))
        self.files.setMinimumHeight(200)
        self.files.header().setStretchLastSection(False)
        self.files.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.files.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.setAcceptDrops(True)
        add, add_dir, self.remove = (self._t(Button(), k) for k in ("conv.add", "conv.add_dir", "conv.remove"))
        add.clicked.connect(self._add_files)
        add_dir.clicked.connect(self._add_folder)
        self.remove.clicked.connect(self._remove)

        self.with_picture = self._t(QRadioButton(), "conv.with_picture")
        self.audio_only = self._t(QRadioButton(), "conv.audio_only")
        self.codec = ComboBox()
        for c in codecs.CODECS:
            if not (c.apple and not IS_MAC or c.windows and not IS_WIN):
                self.codec.addItem(c.label, c.key)
        self.bitrate = QLineEdit()
        self._t(self.bitrate, "conv.bitrate.auto", "setPlaceholderText")
        self.language = ComboBox()
        for code in ("", *langs):
            self.language.addItem("", code)
        self.channels = ComboBox()
        self.keep = self._t(Switch(), "conv.keep")
        self.out_dir = Button()
        self.out_dir.clicked.connect(self._choose_folder)
        self._folder = ""
        self._choose(last_choice(settings))
        for w in (self.with_picture, self.audio_only, self.keep):
            w.toggled.connect(self._refresh)
        self.codec.currentIndexChanged.connect(self._fill_channels)
        for w in (self.codec, self.language, self.channels):
            w.currentIndexChanged.connect(self._refresh)
        self.bitrate.editingFinished.connect(self._refresh)

        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)   # macOS: not at hint size
        mode = QHBoxLayout()
        mode.addWidget(self.with_picture)
        mode.addWidget(self.audio_only)
        mode.addStretch()
        form.addRow(self._t(QLabel(), "conv.output"), mode)
        form.addRow(self._t(QLabel(), "exp.codec"), self.codec)
        form.addRow(self._t(QLabel(), "conv.lang"), self.language)
        form.addRow("", self._t(hint(), "conv.lang.hint"))
        form.addRow("", self.keep)
        form.addRow(self._t(QLabel(), "conv.out"), self.out_dir)
        adv = self._t(Section("convert_advanced", expanded=False, nested=True), "conv.advanced", "set_title")
        adv_form = QFormLayout()
        adv_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        adv_form.addRow(self._t(QLabel(), "exp.bitrate"), self.bitrate)
        adv_form.addRow(self._t(QLabel(), "conv.ch"), self.channels)
        adv_form.addRow("", self._t(hint(), "conv.ch.hint"))
        adv.add(adv_form)

        self.current, self.total = QProgressBar(), QProgressBar()
        self.current.setRange(0, 100)
        self.current_text, self.total_text = QLabel(), QLabel()
        self.start = self._t(Button(), "conv.start")
        self.start.setDefault(True)
        self.start.clicked.connect(self._start)
        self.cancel = self._t(Button(), "cut.cancel")
        self.cancel.clicked.connect(self._cancel)
        self.cancel.setEnabled(False)

        top = QHBoxLayout()
        for b in (add, add_dir, self.remove):
            top.addWidget(b)
        top.addStretch()
        bottom = QGridLayout()
        bottom.setColumnStretch(1, 1)
        bottom.setColumnMinimumWidth(2, 56)
        for row, (key, bar, text) in enumerate((("conv.current", self.current, self.current_text),
                                                ("conv.total", self.total, self.total_text))):
            bottom.addWidget(self._t(QLabel(), key), row, 0)
            bottom.addWidget(bar, row, 1, Qt.AlignmentFlag.AlignVCenter)
            bottom.addWidget(text, row, 2)
        bottom.addWidget(self.cancel, 0, 3, 2, 1)
        bottom.addWidget(self.start, 0, 4, 2, 1)
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.files, 1)
        lay.addLayout(form)
        lay.addWidget(adv)
        lay.addLayout(bottom)
        self.retranslate()

    def _t(self, obj, key: str, method: str = "setText"):
        self._tr.append((obj, key, method))
        return obj

    def retranslate(self) -> None:
        """Every text in the current language (the window stays open while Synchron is used)."""
        for obj, key, method in self._tr:
            getattr(obj, method)(tr(key))
        self.files.setHeaderLabels([tr("conv.col." + k) for k in ("file", "status")])
        for i in range(self.language.count()):
            code = self.language.itemData(i)
            self.language.setItemText(i, tr("dublang." + code) if code else tr("conv.lang.all"))
        self.out_dir.setText(self._folder or tr("conv.out.next_to"))
        self._refresh()

    # -- files -----------------------------------------------------------------------------------
    def _add_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, tr("conv.add"), "", f"{tr('dlg.filter_all')} ({self._ext})")
        self._add(paths)

    def _add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("conv.add_dir"))
        if folder:
            pats = self._ext.split()
            self._add(sorted(str(p) for p in Path(folder).iterdir() if any(p.match(x) for x in pats)))

    def dragEnterEvent(self, e) -> None:  # noqa: N802
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:  # noqa: N802
        self._add([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    def _add(self, paths) -> None:
        known = {m.path for m in self._media}
        for p in paths:
            if p in known or Path(p).is_dir():
                continue
            m = convert.probe(p, self._tools.ffprobe)
            if m is None or not m.tracks:
                continue                          # not media, or no audio to convert
            self._media.append(m)
            self.files.addTopLevelItem(QTreeWidgetItem([Path(p).name, ""]))
        self._refresh()

    def _remove(self) -> None:
        for item in self.files.selectedItems():
            self._made.pop(self._media.pop(self.files.indexOfTopLevelItem(item)).path, None)
            self.files.takeTopLevelItem(self.files.indexOfTopLevelItem(item))
        self._refresh()

    def _choose_folder(self) -> None:
        self._folder = QFileDialog.getExistingDirectory(self, tr("conv.out")) or ""
        self.out_dir.setText(self._folder or tr("conv.out.next_to"))
        self._refresh()

    # -- settings and the plan per file ----------------------------------------------------------
    def settings(self) -> convert.ConvertSettings:
        return convert.ConvertSettings(codec=self.codec.currentData(), bitrate=self.bitrate.text().strip(),
                                       language=self.language.currentData(),
                                       with_picture=self.with_picture.isChecked(),
                                       keep_original=self.keep.isChecked(), out_dir=self._folder,
                                       channels=self.channels.currentData())

    def _choose(self, s: convert.ConvertSettings) -> None:
        codec = self.codec.findData(s.codec)            # another system may not have it
        self.codec.setCurrentIndex(codec if codec >= 0 else self.codec.findData(convert.ConvertSettings().codec))
        self._fill_channels()
        self.channels.setCurrentIndex(max(0, self.channels.findData(s.channels)))
        self.language.setCurrentIndex(max(0, self.language.findData(s.language)))
        (self.with_picture if s.with_picture else self.audio_only).setChecked(True)
        self.keep.setChecked(s.keep_original)
        self.bitrate.setText(s.bitrate)
        self._folder = s.out_dir

    def _waiting(self) -> list[tuple[int, convert.Media]]:
        """The files with something to convert that hasn't been done with these settings."""
        s = self.settings()
        return [(i, m) for i, m in enumerate(self._media) if convert.plan(m, s)[0] and self._made.get(m.path) != s]

    def _fill_channels(self) -> None:
        """What the codec takes. The choice stays if it can; the most channels stay the most."""
        n = self.channels.currentData() if self.channels.currentIndex() > 0 else None
        self.channels.blockSignals(True)
        self.channels.clear()
        for ch in convert.channel_choices(self.codec.currentData()):
            self.channels.addItem(codecs.layout_name(ch).capitalize(), ch)
        self.channels.setCurrentIndex(max(0, self.channels.findData(n)))
        self.channels.blockSignals(False)

    def _refresh(self) -> None:
        self.keep.setEnabled(self.with_picture.isChecked())
        s = self.settings()
        short = codecs.BY_KEY[s.codec].short
        for i, m in enumerate(self._media):
            tracks, suffix = convert.plan(m, s)
            conv = {t.index: br for t, br in tracks}
            parts = []
            for t in m.tracks:          # every track, in the file's order
                br = conv.get(t.index, "")
                source = f"{t.language} {codecs.describe_audio(vars(t))}"
                if not tracks:
                    parts.append(source)
                elif t.index not in conv:
                    parts.append(f"{source}: " + tr("conv.stays" if s.with_picture else "conv.left_out"))
                elif br == "copy":
                    parts.append(f"{source}: " + tr("conv.copy", c=short))
                else:
                    ch = convert.channels_out(t, s)
                    ch = codecs.channel_plan(codecs.BY_KEY[s.codec], {"channels": ch})[1]
                    parts.append(f"{source} → {short} {br or ''}".strip()
                                 + f" {codecs.layout_name(ch)}"
                                 + (tr("conv.keeps") if s.with_picture and s.keep_original else ""))
            if tracks:
                parts[0] = f"{suffix[1:].upper()}: {parts[0]}"
            else:
                parts.append(tr("conv.no_track"))
            item = self.files.topLevelItem(i)
            item.setData(0, Qt.ItemDataRole.UserRole, "  |  ".join(parts))
            item.setToolTip(0, "\n".join([m.path, "", *parts, *(["", convert.output_path(m, s, suffix)] if tracks
                                                                else [])]))
            made = self._made.get(m.path) == s
            if made or item.text(1) == "✓":
                item.setText(1, "✓" if made else "")
        self.start.setEnabled(self._worker is None and bool(self._waiting()))

    # -- running ---------------------------------------------------------------------------------
    def _start(self) -> None:
        s, jobs = self.settings(), self._waiting()
        remember_choice(self._settings, s)
        self._done, self._failed, self._count = 0, 0, len(jobs)
        self.total.setRange(0, 100 * len(jobs))
        self._show_progress(jobs[0][0], 0)
        self._worker = ConvertWorker(self._tools, jobs, s)
        self._worker.progress.connect(self._show_progress)
        self._worker.finished_file.connect(self._file_done)
        self._worker.finished.connect(self._all_done)
        self.start.setEnabled(False)
        self.remove.setEnabled(False)       # the worker reports by row
        self.cancel.setEnabled(True)
        self._worker.start()

    def _show_progress(self, row: int, fraction: float) -> None:
        percent, item = int(fraction * 100), self.files.topLevelItem(row)
        if not item.text(1).endswith("%"):         # the next file: keep it in view
            self.files.scrollToItem(item)
        item.setText(1, f"{percent}%")
        self.current.setValue(percent)
        self.current_text.setText(f"{percent}%")
        self.total.setValue(100 * self._done + percent)
        self.total_text.setText(f"{self._done} / {self._count}")

    def _file_done(self, row: int, error: str) -> None:
        item = self.files.topLevelItem(row)
        item.setText(1, "✓" if not error else "✗ " + error.splitlines()[0][:80])
        item.setToolTip(1, error)
        if not error:
            self._made[self._media[row].path] = self._worker._settings
        self._done += 1
        self._failed += bool(error)
        self.total.setValue(100 * self._done)
        self.total_text.setText(f"{self._done} / {self._count}")

    def _idle(self) -> None:
        self._worker = None
        for i in range(self.files.topLevelItemCount()):
            if self.files.topLevelItem(i).text(1).endswith("%"):
                self.files.topLevelItem(i).setText(1, "")          # stopped in the middle
        self.remove.setEnabled(True)
        self.cancel.setEnabled(False)
        self._refresh()

    def _all_done(self) -> None:
        self._idle()
        QMessageBox.information(self, tr("conv.title"),
                                tr("conv.summary", ok=self._done - self._failed, failed=self._failed))

    def _cancel(self) -> None:
        if self._worker:
            self._worker.stop()

    def _ask_stop(self) -> bool:
        box = QMessageBox(QMessageBox.Icon.Warning, tr("conv.ask_stop.title"), tr("conv.ask_stop.title"), parent=self)
        box.setInformativeText(tr("conv.ask_stop.text"))
        stop = box.addButton(tr("ask.quit_export.stop"), QMessageBox.ButtonRole.DestructiveRole)
        keep = box.addButton(tr("conv.ask_stop.keep"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(keep)
        box.exec()
        return box.clickedButton() is stop

    def confirm_stop(self) -> bool:
        """Closing while converting: ask, and if confirmed stop it. False: it goes on."""
        if self._worker and not self._ask_stop():
            return False
        if self._worker:                                         # it may have ended during the question
            self._worker.finished.disconnect(self._all_done)     # no summary
            self._cancel()
            self._worker.wait()
            self._idle()
        return True

    def reject(self) -> None:
        """Esc or the window's X."""
        if self.confirm_stop():
            super().reject()
