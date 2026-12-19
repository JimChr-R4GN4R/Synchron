"""The dub track gets the chosen language, never the one of the file it came from."""
from __future__ import annotations

from synchron.core import codecs as C
from synchron.core.ffmpeg_utils import FFTools
from synchron.core.video_processor import Exporter
from synchron.models import ExportSettings, SyncProfile, SyncSettings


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
