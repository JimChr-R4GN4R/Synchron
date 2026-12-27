"""What a bug report needs is in synchron.log: the versions and the errors that nothing caught."""
from __future__ import annotations

import logging
import shutil
import sys
import threading

import pytest
from PySide6.QtCore import QThread, QTimer
from PySide6.QtWidgets import QApplication

import synchron
from synchron import logging_setup
from synchron.config import AppConfig
from synchron.core.ffmpeg_utils import FFTools, ffmpeg_version
from synchron.ui import window


@pytest.fixture
def start(tmp_path, monkeypatch):
    """Start the log in a folder of the test; returns what reads it. Everything is put back afterwards."""
    root = logging.getLogger()
    before = root.handlers[:], root.level
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    monkeypatch.setattr(logging_setup, "log_dir", lambda: tmp_path)
    monkeypatch.setattr(logging_setup, "resolve_tools", lambda *_: FFTools("my-ffmpeg", "my-ffprobe"))
    monkeypatch.setattr(logging_setup, "ffmpeg_version", lambda tool: "ffmpeg version 7.1.1")

    def go(**settings):
        others = set(threading.enumerate())
        logging_setup.start_logging(AppConfig({"logging": settings}))
        for t in set(threading.enumerate()) - others:
            t.join(5)
        return lambda: (tmp_path / "synchron.log").read_text(encoding="utf-8")
    yield go
    for h in root.handlers:
        h.close()
    root.handlers[:] = before[0]
    root.setLevel(before[1])


def fail(text: str = "broken") -> None:
    raise ValueError(text)


def test_versions_are_at_the_start(start):
    text = start()()
    assert f"Starting Synchron {synchron.__version__} on " in text
    assert "ffmpeg version 7.1.1 (my-ffmpeg)" in text


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_version_of_the_real_ffmpeg():
    version = ffmpeg_version(shutil.which("ffmpeg"))
    assert version.startswith("ffmpeg version ")
    assert "Copyright" not in version and "\n" not in version


def test_starts_without_ffmpeg(start, monkeypatch):
    def missing(*_):
        raise logging_setup.FFmpegError("Could not locate 'ffmpeg'")
    monkeypatch.setattr(logging_setup, "resolve_tools", missing)
    text = start()()
    assert "Could not locate 'ffmpeg'" in text
    assert "Unexpected error" not in text


def test_errors_of_the_window_and_of_threads_are_written(start):
    app = QApplication.instance() or QApplication([])
    read = start()

    class Job(QThread):
        def run(self) -> None:
            {}["from a QThread"]

    job = Job()
    job.start()
    assert job.wait(5000)
    thread = threading.Thread(target=lambda: [].index("from a thread"))
    thread.start()
    thread.join(5)
    QTimer.singleShot(0, lambda: fail("from a slot"))
    QTimer.singleShot(50, app.quit)
    app.exec()
    text = read()
    assert text.count("Unexpected error") == 3
    assert "KeyError: 'from a QThread'" in text and "ValueError: from a slot" in text and "in fail" in text


def test_a_repeated_error_is_written_once(start):
    read = start()
    for _ in range(3):
        try:
            fail()
        except ValueError:
            sys.excepthook(*sys.exc_info())
    assert read().count("Unexpected error") == 1


@pytest.mark.parametrize("console", [True, False])
def test_the_console_shows_an_error_once(start, capsys, console):
    start(console=console)
    try:
        fail("shown")
    except ValueError:
        sys.excepthook(*sys.exc_info())
    assert capsys.readouterr().err.count("ValueError: shown") == 1


def test_ctrl_c_is_not_an_error(start):
    read = start()
    sys.excepthook(KeyboardInterrupt, KeyboardInterrupt(), None)
    assert "Unexpected error" not in read()


def test_help_menu_opens_the_folder_of_the_log(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    opened = []
    monkeypatch.setattr(window, "log_dir", lambda: tmp_path)
    monkeypatch.setattr(window, "open_file", opened.append)
    w = window.MainWindow(AppConfig())
    w._autosave.timeout.disconnect()
    assert w.a_log in w.m_help.actions()
    w.a_log.trigger()
    assert opened == [str(tmp_path)]
    w.deleteLater()
