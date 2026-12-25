"""Preview of a dub whose sound starts later inside its file (e.g. a video used as the dub)."""
from __future__ import annotations

from synchron.ui import cuts as C


def preview_cmd(monkeypatch, cuts):
    seen = {}
    monkeypatch.setattr(C, "run_streaming", lambda cmd, *_: seen.setdefault("cmd", cmd))
    C.make_preview("ffmpeg", "dub.mp4", cuts, 1.0, "out.wav")
    return seen["cmd"][seen["cmd"].index("-filter_complex") + 1]


def test_preview_starts_at_the_first_sample(monkeypatch):
    fc = preview_cmd(monkeypatch, [{"src": 2.3, "gap_ms": 1000}])
    assert fc.startswith("[0:a:0]asetpts=N/SR/TB[d];[d]asplit=2")
    fc = preview_cmd(monkeypatch, [])
    assert fc == "[0:a:0]asetpts=N/SR/TB[d];[d]anull[p]"


def test_player_offset_makes_up_for_the_delay():
    off = C.player_offset_ms
    # the player plays the dub file itself: start it 500 ms earlier (in video time, so / tempo)
    assert off(300, 0, 0.5, 1.0, from_preview_file=False) == -200
    assert off(300, 20, 0.5, 0.5, from_preview_file=False) == 300 - 20 - 1000
    # a preview file already starts at the first sample; a dub without delay is unchanged
    assert off(300, 0, 0.5, 1.0, from_preview_file=True) == 300
    assert off(300, 0, 0.0, 1.0, from_preview_file=False) == 300
    # the speaker / headphone latency always applies
    assert off(300, 40, 0.0, 1.0, from_preview_file=True) == 260


def test_export_and_preview_start_the_dub_at_its_first_sample(monkeypatch):
    from synchron.core import codecs
    from synchron.core.ffmpeg_utils import FFTools
    from synchron.core.sync_engine import FIRST_SAMPLE
    from synchron.core.video_processor import Exporter
    from synchron.models import ExportSettings, SyncProfile, SyncSettings

    prof = SyncProfile(video_path="v.mkv", audio_path="dub.mp4", sync=SyncSettings(offset_ms=300),
                       export=ExportSettings(container="mkv"))
    cmd = Exporter(FFTools("ffmpeg", "ffprobe"))._build_base_command(
        prof, "o.mkv", None, audio=codecs.AudioOut(copy=False, encoder="ac3"))
    assert cmd[cmd.index("-filter_complex") + 1].startswith(f"[1:a:0]{FIRST_SAMPLE},")
    assert preview_cmd(monkeypatch, []).startswith(f"[0:a:0]{FIRST_SAMPLE}[d]")
