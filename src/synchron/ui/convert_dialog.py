"""Tools → Batch audio conversion: the window and the thread that converts the files one by one."""
from __future__ import annotations

import dataclasses
import logging
from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QProgressBar, QRadioButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from synchron.core import codecs, convert
from synchron.core.ffmpeg_utils import FFmpegError, encoder_failed
from synchron.core.video_processor import Exporter
from synchron.i18n import IS_MAC, IS_WIN, tr

from .widgets import Button, Section, Switch, hint

log = logging.getLogger(__name__)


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
            s = self._settings
            out = _free_name(convert.output_path(m, s, convert.plan(m, s)[1]))
            c = codecs.BY_KEY[s.codec]
            fallback = "alac" if c.key == "alac-at" else "aac-forced"   # if an Apple / Windows encoder refuses
            try:
                for key in (s.codec, fallback):
                    try:
                        cmd = convert.command(self._ffmpeg, m, dataclasses.replace(s, codec=key), out)
                        self._exporter._run_with_progress(cmd, lambda f, r=row: self.progress.emit(r, f), m.duration)
                        break
                    except FFmpegError as exc:
                        if key == fallback or not (c.apple or c.windows) or not encoder_failed(exc.details,
                                                                                               (c.encoder,)):
                            raise
                self.finished_file.emit(row, "")
            except Exception as exc:  # noqa: BLE001
                Path(out).unlink(missing_ok=True)       # unfinished
                if self._stopped:
                    return
                log.exception("Conversion failed: %s", m.path)
                self.finished_file.emit(row, str(exc))


def _free_name(path: str) -> str:
    """``path``, or "name (2).ext" etc. if it exists: never overwrite anything."""
    p, n = Path(path), 2
    while p.exists():
        p, n = Path(path).with_stem(f"{Path(path).stem} ({n})"), n + 1
    return str(p)


class ConvertDialog(QDialog):
    def __init__(self, parent, tools, langs: tuple[str, ...], media_ext: str) -> None:
        super().__init__(parent)
        self._tr: list[tuple] = []
        self._t(self, "conv.title", "setWindowTitle")
        self.resize(900, 560)
        self._tools, self._ext = tools, media_ext
        self._media: list[convert.Media] = []
        self._worker: ConvertWorker | None = None

        self.files = QTreeWidget()
        self.files.setColumnCount(4)
        self.files.setRootIsDecorated(False)
        self.files.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        for col, mode in enumerate((QHeaderView.ResizeMode.ResizeToContents, QHeaderView.ResizeMode.ResizeToContents,
                                    QHeaderView.ResizeMode.Stretch, QHeaderView.ResizeMode.ResizeToContents)):
            self.files.header().setSectionResizeMode(col, mode)
        self.setAcceptDrops(True)
        add, add_dir, self.remove = (self._t(Button(), k) for k in ("conv.add", "conv.add_dir", "conv.remove"))
        add.clicked.connect(self._add_files)
        add_dir.clicked.connect(self._add_folder)
        self.remove.clicked.connect(self._remove)

        self.with_picture = self._t(QRadioButton(), "conv.with_picture")
        self.audio_only = self._t(QRadioButton(), "conv.audio_only")
        self.with_picture.setChecked(True)
        self.codec = QComboBox()
        for c in codecs.CODECS:
            if not (c.apple and not IS_MAC or c.windows and not IS_WIN):
                self.codec.addItem(c.label, c.key)
        self.codec.setCurrentIndex(self.codec.findData("ac3"))
        self.bitrate = QLineEdit()
        self._t(self.bitrate, "conv.bitrate.auto", "setPlaceholderText")
        self.language = QComboBox()
        for code in ("", *langs):
            self.language.addItem("", code)
        self.channels = QComboBox()
        self._fill_channels()
        self.keep = self._t(Switch(), "conv.keep")
        self.out_dir = Button()
        self.out_dir.clicked.connect(self._choose_folder)
        self._folder = ""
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
        adv = self._t(Section("convert_advanced", expanded=False, nested=True), "sec.advanced", "set_title")
        adv_form = QFormLayout()
        adv_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        adv_form.addRow(self._t(QLabel(), "exp.bitrate"), self.bitrate)
        adv_form.addRow(self._t(QLabel(), "conv.ch"), self.channels)
        adv_form.addRow("", self._t(hint(), "conv.ch.hint"))
        adv.add(adv_form)

        self.total = QProgressBar()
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
        bottom = QHBoxLayout()
        bottom.addWidget(self.total, 1)
        bottom.addWidget(self.cancel)
        bottom.addWidget(self.start)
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
        self.files.setHeaderLabels([tr("conv.col." + k) for k in ("file", "audio", "plan", "status")])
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
            audio = ", ".join(f"{t.language} {codecs.describe_audio(vars(t))}" for t in m.tracks)
            item = QTreeWidgetItem([Path(p).name, audio, "", ""])
            item.setToolTip(0, p)
            self.files.addTopLevelItem(item)
        self._refresh()

    def _remove(self) -> None:
        for item in self.files.selectedItems():
            del self._media[self.files.indexOfTopLevelItem(item)]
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
                if t.index not in conv:
                    parts.append(f"{t.language}: " + tr("conv.stays" if s.with_picture else "conv.left_out"))
                elif br == "copy":
                    parts.append(f"{t.language}: " + tr("conv.copy", c=short))
                else:
                    ch = convert.channels_out(t, s)
                    ch = codecs.channel_plan(codecs.BY_KEY[s.codec], {"channels": ch})[1]
                    parts.append(f"{t.language} → {short} {br or ''}".strip()
                                 + f" {codecs.layout_name(ch)}"
                                 + (tr("conv.keeps") if s.with_picture and s.keep_original else ""))
            text = " · ".join(parts) + f"  ({suffix[1:].upper()})" if tracks else tr("conv.no_track")
            self.files.topLevelItem(i).setText(2, text)
            where = "\n\n" + convert.output_path(m, s, suffix) if tracks else ""
            self.files.topLevelItem(i).setToolTip(2, text.replace(" · ", "\n") + where)
        self.start.setEnabled(any(convert.plan(m, s)[0] for m in self._media) and self._worker is None)

    # -- running ---------------------------------------------------------------------------------
    def _start(self) -> None:
        s = self.settings()
        jobs = [(i, m) for i, m in enumerate(self._media) if convert.plan(m, s)[0]]
        self._done = self._failed = 0
        self.total.setRange(0, len(jobs))
        self.total.setValue(0)
        self._worker = ConvertWorker(self._tools, jobs, s)
        self._worker.progress.connect(lambda row, f: self.files.topLevelItem(row).setText(3, f"{int(f * 100)}%"))
        self._worker.finished_file.connect(self._file_done)
        self._worker.finished.connect(self._all_done)
        self.start.setEnabled(False)
        self.remove.setEnabled(False)       # the worker reports by row
        self.cancel.setEnabled(True)
        self._worker.start()

    def _file_done(self, row: int, error: str) -> None:
        item = self.files.topLevelItem(row)
        item.setText(3, "✓" if not error else "✗ " + error.splitlines()[0][:80])
        item.setToolTip(3, error)
        self._done += 1
        self._failed += bool(error)
        self.total.setValue(self._done)

    def _idle(self) -> None:
        self._worker = None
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
