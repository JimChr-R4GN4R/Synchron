"""MKV without ffmpeg's tags: the only tag left is ENCODER=Synchron on the dub."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from synchron.core import codecs as C
from synchron.core.ffmpeg_utils import FFTools
from synchron.core.video_processor import Exporter
from synchron.models import ExportSettings, SyncProfile, SyncSettings

FFMPEG, FFPROBE = shutil.which("ffmpeg"), shutil.which("ffprobe")


def command(video, dub, out, container, transcode=False):
    ex = Exporter(FFTools(FFMPEG or "ffmpeg", FFPROBE or "ffprobe"), stretch_backend="ffmpeg")
    prof = SyncProfile(video_path=video, audio_path=dub, sync=SyncSettings(offset_ms=300),
                       export=ExportSettings(container=container, keep_original_audio=True,
                                             transcode_video=transcode))
    return ex._build_base_command(prof, out, None, audio=C.AudioOut(copy=False, encoder="ac3"))


def test_mp4_is_unchanged():
    assert "+bitexact" not in command("v.mp4", "d.ac3", "o.mp4", "mp4")


def test_a_reencoded_video_says_synchron_too():
    cmd = command("v.mkv", "d.ac3", "o.mkv", "mkv", transcode=True)
    assert cmd[cmd.index("-metadata:s:v:0") + 1] == "encoder=Synchron"


@pytest.mark.skipif(not (FFMPEG and FFPROBE), reason="needs ffmpeg")
def test_mkv_has_only_the_synchron_tag(tmp_path):
    v, d, out = tmp_path / "v.mkv", tmp_path / "d.ac3", tmp_path / "o.mkv"
    ff = [FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i"]
    subprocess.run(ff + ["testsrc=s=160x120:r=25", "-f", "lavfi", "-i", "sine", "-t", "2", "-c:v", "mpeg4",
                         "-c:a", "aac", str(v)], check=True)           # an ffmpeg-made source: has ENCODER tags
    subprocess.run(ff + ["sine=f=300", "-t", "2", "-c:a", "ac3", str(d)], check=True)
    subprocess.run(command(str(v), str(d), str(out), "mkv"), check=True, capture_output=True)
    info = json.loads(subprocess.run([FFPROBE, "-v", "error", "-show_entries", "stream_tags", "-of", "json",
                                      str(out)], capture_output=True, text=True, check=True).stdout)
    tags = [{k.upper(): v for k, v in s.get("tags", {}).items()} for s in info["streams"]]
    assert tags[1]["ENCODER"] == "Synchron" and tags[1]["_STATISTICS_TAGS"] == "DURATION"
    assert not any(v.startswith(("Lavf", "Lavc")) for t in tags for v in t.values())
