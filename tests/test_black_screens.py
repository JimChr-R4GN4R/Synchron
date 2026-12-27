"""Find black screens: its results come also when the section is closed, and only for the video that is open."""
from __future__ import annotations

import shutil
import subprocess

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from synchron.config import load_config
from synchron.i18n import tr
from synchron.ui.window import MainWindow

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


@pytest.fixture
def window(tmp_path):
    QApplication.instance() or QApplication([])
    video = str(tmp_path / "v.mkv")
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=64x36:r=25:d=6", "-vf",
                    "drawbox=enable='between(t,2,4)':color=black:t=fill", "-c:v", "mpeg4", video], check=True)
    w = MainWindow(load_config())
    w.settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)      # not the user's
    w._autosave.timeout.disconnect()
    w.set_video(video, mark=False)
    w.show()
    w.cuts_section.set_expanded(True)
    yield w
    w._cancel_black()
    assert all(job.wait(10000) for job in list(w._workers))
    w.hide()
    w.deleteLater()     # not close(): closeEvent saves to the user's real settings


def finish(w) -> None:
    assert w._black_worker.wait(10000)
    QTest.qWait(50)


def test_the_results_are_there_when_the_section_opens_again(window):
    window.cuts_section.set_expanded(False)
    QTest.qWait(500)                    # it closes slowly
    window.detect_black()
    finish(window)
    assert window.black_list.count() == 1 and not window.black_list.isHidden()


def test_another_video_ends_the_search(window):
    window.detect_black()
    window.set_video(window.profile.video_path, mark=False)
    finish(window)
    assert window.black_box.isHidden() and window.detect_btn.isEnabled()


def test_the_button_says_cancel_again(window):
    window._on_black_done([])
    assert window.black_cancel.text() == "OK"
    window.detect_black()
    assert window.black_cancel.text() == tr("cut.cancel")


def test_a_failed_search_leaves_nothing_open(window, monkeypatch):
    errors = []
    monkeypatch.setattr(window, "_error", errors.append)
    window.profile.video_path += ".gone"
    window.detect_black()
    finish(window)
    assert len(errors) == 1 and window.black_box.isHidden() and window.detect_btn.isEnabled()
