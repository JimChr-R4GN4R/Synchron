"""The dub track gets the chosen language, never the one of the file it came from."""
from __future__ import annotations

from PySide6.QtWidgets import QApplication

from synchron.config import load_config
from synchron.core import codecs as C
from synchron.core.ffmpeg_utils import FFTools
from synchron.core.video_processor import Exporter
from synchron.models import ExportSettings, SyncProfile, SyncSettings
from synchron.ui.window import MainWindow


def command(audio, **export):
    ex = Exporter(FFTools("ffmpeg", "ffprobe"), stretch_backend="ffmpeg")
    prof = SyncProfile(video_path="v.mkv", audio_path="d.ac3", sync=SyncSettings(offset_ms=300),
                       export=ExportSettings(container="mkv", **export))
    return ex._build_base_command(prof, "o.mkv", None, audio=audio)


def test_default_is_greek_for_copy_and_encode():
    for audio in (C.AudioOut(copy=True, shift_ms=300), C.AudioOut(copy=False, encoder="eac3"), None):
        cmd = command(audio)
        i = cmd.index("language=gre")
        assert cmd[i - 1] == "-metadata:s:a:0"


def test_chosen_and_unset_language():
    assert "language=eng" in command(C.AudioOut(copy=True), dub_language="eng")
    assert "language=und" in command(C.AudioOut(copy=True), dub_language="")


def test_old_projects_get_the_default():
    assert ExportSettings.from_dict({"container": "mkv"}).dub_language == "gre"
    assert ExportSettings.from_dict({"dub_language": "ita"}).dub_language == "ita"


def test_window_collects_and_loads_the_choice():
    QApplication.instance() or QApplication([])
    w = MainWindow(load_config())
    w.apply_settings(SyncSettings(), ExportSettings(dub_language="ita"))
    assert w.export_settings().dub_language == "ita"
    w.dub_lang.setCurrentIndex(w.dub_lang.findData("eng"))
    assert w.export_settings().dub_language == "eng"
    w.apply_settings(SyncSettings(), ExportSettings(dub_language="jpn"))    # not in the list: kept
    assert w.export_settings().dub_language == "jpn"
    w.deleteLater()     # not close(): closeEvent saves the window layout / session to the user's real settings
