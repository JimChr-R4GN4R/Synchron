"""Batch audio conversion: what the thread leaves on the disk, stopping it, and the window around it."""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from synchron import i18n
from synchron.config import load_config
from synchron.core import codecs, convert, video_processor
from synchron.core.ffmpeg_utils import FFmpegError
from synchron.core.video_processor import ExportCancelled, Exporter
from synchron.ui import widgets
from synchron.ui.convert_dialog import ConvertDialog, ConvertWorker, last_choice
from synchron.ui.window import MainWindow

TOOLS = SimpleNamespace(ffmpeg="ffmpeg", ffprobe="ffprobe")


def media(path) -> convert.Media:
    return convert.Media(str(path), "h264", [convert.Track(0, "aac", "", 256000, 2, "stereo", 48000, "gre")], [], 1.0)


def worker(tmp_path, run, codec="ac3", files=("a.mkv", "b.mkv")):
    """A worker whose ffmpeg is ``run(output)``, and the list of what it reports."""
    w = ConvertWorker(TOOLS, [(i, media(tmp_path / f)) for i, f in enumerate(files)],
                      convert.ConvertSettings(codec=codec))
    w._exporter._run_with_progress = lambda cmd, cb, total, size: run(cmd)
    reports = []
    w.finished_file.connect(lambda row, error: reports.append((row, error)))
    return w, reports


def write(cmd) -> None:
    Path(cmd[-1]).write_text("new")


def test_no_file_is_overwritten(tmp_path):
    (tmp_path / "a [AC3].mkv").write_text("old")
    w, reports = worker(tmp_path, write)
    w.run()
    assert reports == [(0, ""), (1, "")]
    assert {p.name: p.read_text() for p in tmp_path.iterdir()} == {
        "a [AC3].mkv": "old", "a [AC3] (2).mkv": "new", "b [AC3].mkv": "new"}


def test_a_file_gets_its_name_only_when_it_is_complete(tmp_path):
    names = []
    w, _reports = worker(tmp_path, lambda cmd: (write(cmd), names.extend(p.name for p in tmp_path.iterdir())),
                         files=("a.mkv",))
    w.run()
    assert len(names) == 1 and ".part" in names[0]
    assert [p.name for p in tmp_path.iterdir()] == ["a [AC3].mkv"]


def test_a_failed_file_is_deleted_and_the_next_one_is_converted(tmp_path):
    def run(cmd):
        write(cmd)
        if "a.mkv" in cmd[cmd.index("-i") + 1]:
            raise FFmpegError("disk full")
    w, reports = worker(tmp_path, run)
    w.run()
    assert reports == [(0, "disk full"), (1, "")]
    assert [p.name for p in tmp_path.iterdir()] == ["b [AC3].mkv"]


def test_an_encoder_of_the_system_that_refuses_is_replaced(tmp_path):
    used = []

    def run(cmd):
        used.append(cmd[cmd.index("-c:a:0") + 1])
        if used[-1] == "aac_mf":
            raise FFmpegError("failed", "[aac_mf] Error while opening encoder")
        write(cmd)
    w, reports = worker(tmp_path, run, codec="aac-mf", files=("a.mkv",))
    w._settings.bitrate = "320k"        # not the same bitrate as the source: it is encoded
    w._jobs[0][1].tracks[0].codec = "ac3"
    w.run()
    assert used == ["aac_mf", "aac"] and reports == [(0, "")]


def test_cancel_deletes_the_unfinished_file_and_starts_no_other(tmp_path):
    def run(cmd):
        write(cmd)
        w.stop()
        w._exporter._check_cancelled()
    w, reports = worker(tmp_path, run)
    w.run()
    assert reports == [] and list(tmp_path.iterdir()) == []


SLEEP = [sys.executable, "-c", "import time; time.sleep(30)"]


def test_a_cancel_between_two_files_starts_nothing(monkeypatch):
    ex = Exporter(TOOLS)
    ex.cancel()
    monkeypatch.setattr(video_processor.subprocess, "Popen", lambda *a, **k: pytest.fail("started"))
    with pytest.raises(ExportCancelled):
        ex._run_with_progress(SLEEP, None, 0)


def test_a_cancel_while_ffmpeg_is_starting_stops_it(monkeypatch):
    ex, popen = Exporter(TOOLS), subprocess.Popen

    def start(*args, **kwargs):
        proc = popen(*args, **kwargs)
        ex.cancel()                     # the exporter doesn't know the process yet
        return proc
    monkeypatch.setattr(video_processor.subprocess, "Popen", start)
    began = time.monotonic()
    with pytest.raises(ExportCancelled):
        ex._run_with_progress(SLEEP, None, 0)
    assert time.monotonic() - began < 20


# ------------------------------------------------------------------ the window
@pytest.fixture
def dialog(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr(widgets, "_settings", settings)
    monkeypatch.setattr(convert, "probe", lambda path, ffprobe: media(path))
    d = ConvertDialog(None, TOOLS, ("gre", "eng"), "*.mkv", settings)
    d._add(["film.mkv"])
    yield d
    d._worker = None
    d.deleteLater()


def test_a_file_that_is_added_is_read_again(dialog, monkeypatch):
    monkeypatch.setitem(codecs._video_cache, "new.ts", {"starts": {"a:0": 1.0}})       # of the one that it replaced
    dialog._add(["new.ts"])
    assert "new.ts" not in codecs._video_cache


class FakeWorker:
    def __init__(self, settings=None):
        self._settings = settings
        self.stopped, self.finished = False, SimpleNamespace(disconnect=lambda slot: None)

    def stop(self):
        self.stopped = True

    def wait(self):
        pass


@pytest.mark.parametrize("stop", [False, True])
def test_closing_while_converting_asks_first(dialog, monkeypatch, stop):
    monkeypatch.setattr(dialog, "_ask_stop", lambda: stop)
    w = dialog._worker = FakeWorker()
    dialog.show()
    dialog.close()
    assert (w.stopped, dialog.isVisible(), dialog._worker is None) == (stop, not stop, stop)


def test_closing_when_nothing_runs_does_not_ask(dialog, monkeypatch):
    monkeypatch.setattr(dialog, "_ask_stop", lambda: pytest.fail("asked"))
    dialog.show()
    dialog.close()
    assert not dialog.isVisible()


def test_the_texts_follow_the_language(dialog, monkeypatch):
    def texts():
        dialog.retranslate()
        return [dialog.windowTitle(), dialog.start.text(), dialog.out_dir.text(), dialog.language.itemText(0),
                dialog.language.itemText(1), dialog.files.headerItem().text(0)]
    monkeypatch.setattr(i18n.lang, "code", "en")
    english = texts()
    monkeypatch.setattr(i18n.lang, "code", "el")
    greek = texts()
    assert english[1] == "Convert" and all(a != b for a, b in zip(english, greek))
    assert dialog.language.itemData(1) == "gre" and dialog.files.topLevelItemCount() == 1


def test_every_text_is_translated(dialog):
    assert not [key for _obj, key, _method in dialog._tr if i18n.tr(key) == key]


def test_a_long_name_leaves_room_for_the_status(dialog):
    dialog._add(["a long name " * 18 + ".mkv"])
    dialog.show()
    QApplication.processEvents()
    assert sum(dialog.files.columnWidth(i) for i in range(2)) == dialog.files.viewport().width()


def test_both_bars_move_during_a_file(dialog):
    dialog._done, dialog._count = 1, 4
    dialog.total.setRange(0, 400)
    dialog._show_progress(0, 0.5)
    assert (dialog.current.value(), dialog.total.value(), dialog.total_text.text()) == (50, 150, "1 / 4")


def choose(d, **choices) -> None:
    d._choose(convert.ConvertSettings(**choices))
    d._refresh()


def test_the_choices_are_there_the_next_time(dialog, tmp_path, monkeypatch):
    monkeypatch.setattr(ConvertWorker, "start", lambda self: None)
    chosen = convert.ConvertSettings(codec="flac", bitrate="320k", language="eng", with_picture=False,
                                     keep_original=True, channels=2, out_dir=str(tmp_path))
    dialog._media[0].tracks[0].language = "eng"
    choose(dialog, **vars(chosen))
    dialog._start()
    d = ConvertDialog(None, TOOLS, ("gre", "eng"), "*.mkv", dialog._settings)
    assert d.settings() == chosen and d.out_dir.text() == str(tmp_path)
    d.deleteLater()


@pytest.mark.parametrize("saved", ["{", "3", '{"codec": "gone", "language": "xxx", "out_dir": "Z:/not there"}'])
def test_choices_that_cannot_be_used_become_the_usual_ones(dialog, saved):
    dialog._settings.setValue("convert", saved)
    dialog._choose(last_choice(dialog._settings))
    s = dialog.settings()
    assert (s.codec, s.language, s.out_dir) == ("ac3", "", "")


def test_a_converted_file_is_not_converted_again_with_the_same_settings(dialog):
    dialog._add(["b.mkv"])
    dialog._done, dialog._failed, dialog._count = 0, [], 2
    dialog._worker = FakeWorker(dialog.settings())
    dialog._file_done(0, "")
    dialog._file_done(1, "disk full")
    dialog._idle()
    assert [i for i, _ in dialog._waiting()] == [1]             # only the one that failed
    choose(dialog, codec="flac")
    assert [i for i, _ in dialog._waiting()] == [0, 1] and dialog.files.topLevelItem(0).text(1) == ""
    choose(dialog, codec="ac3")
    assert dialog.files.topLevelItem(0).text(1) == "✓"


def test_closing_the_window_keeps_its_list(monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(convert, "probe", lambda path, ffprobe: media(path))
    w = MainWindow(load_config())
    w._autosave.timeout.disconnect()
    w.tools = TOOLS
    w.open_convert()
    w._convert._add(["film.mkv"])
    w._convert.close()
    w.open_convert()
    assert w._convert.isVisible() and w._convert.files.topLevelItemCount() == 1
    w._convert.close()
    w.deleteLater()
