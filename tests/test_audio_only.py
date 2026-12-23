"""MKA export: only the dub, as it ends up in the video (issue #40)."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from synchron.core import codecs as C
from synchron.core import sync_engine
from synchron.core.ffmpeg_utils import FFTools
from synchron.core.video_processor import Exporter
from synchron.models import ExportSettings, SyncProfile, SyncSettings

FFMPEG, FFPROBE = shutil.which("ffmpeg"), shutil.which("ffprobe")
AC3 = {"codec": "ac3", "profile": "", "bitrate": 192000, "channels": 2, "layout": "stereo", "rate": 48000}


@pytest.mark.parametrize("offset,mode", [(0, "copy"), (300, "encode")])
def test_an_offset_is_put_into_the_audio(monkeypatch, offset, mode):
    monkeypatch.setattr(C, "probe_audio", lambda path, ffprobe, track=0: AC3)
    plan = sync_engine.build_plan(SyncSettings(offset_ms=offset))
    d = C.audio_decision("d.ac3", ExportSettings(container="mka", audio_codec="auto"), plan, False, "ffprobe")
    assert d.mode == mode and d.why == "offset"


@pytest.mark.skipif(not (FFMPEG and FFPROBE), reason="needs ffmpeg")
def test_mka_has_only_the_dub(tmp_path):
    v, d, out = tmp_path / "v.mkv", tmp_path / "d.wav", tmp_path / "o.mka"
    meta = tmp_path / "meta.txt"
    meta.write_text(";FFMETADATA1\ntitle=The Film\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=1000\ntitle=One\n")
    ff = [FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i"]
    subprocess.run(ff + ["testsrc=s=160x120:r=25", "-f", "lavfi", "-i", "sine", "-i", str(meta), "-map_metadata", "2",
                         "-t", "2", "-c:v", "mpeg4", "-c:a", "aac", str(v)], check=True)
    subprocess.run(ff + ["sine=f=300", "-t", "2", "-c:a", "pcm_f32le", str(d)], check=True)
    prof = SyncProfile(video_path=str(v), audio_path=str(d), sync=SyncSettings(offset_ms=300),
                       export=ExportSettings(container="mka", audio_codec="ac3", keep_original_audio=True,
                                             transcode_video=True))
    Exporter(FFTools(FFMPEG, FFPROBE), stretch_backend="ffmpeg").export(prof, str(out))
    info = json.loads(subprocess.run([FFPROBE, "-v", "error", "-show_entries", "stream=codec_name:stream_tags=title"
                                      ":format=duration:format_tags=title", "-show_chapters", "-of", "json", str(out)],
                                     capture_output=True, text=True, check=True).stdout)
    assert [s["codec_name"] for s in info["streams"]] == ["ac3"]
    assert info["streams"][0]["tags"]["title"] == "Dubbed"
    assert info["chapters"] == [] and "title" not in info["format"].get("tags", {})      # nothing of the film's
    assert abs(float(info["format"]["duration"]) - 2.3) < 0.1        # 300 ms of silence first
