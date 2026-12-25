"""HEVC that is copied into an MP4 gets the name that Apple's players know."""
from __future__ import annotations

import shutil
import subprocess

import pytest

from synchron.core.ffmpeg_utils import FFTools
from synchron.core.video_processor import Exporter
from synchron.models import ExportSettings, SyncProfile


def tag(path: str) -> str:
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_tag_string", "-of",
           "csv=p=0", path]
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
@pytest.mark.parametrize("encoder, source, expected", [
    ("libx265", "mkv", "hvc1"), ("libx265", "ts", "hvc1"), ("libx265", "mp4", "hvc1"), ("libx264", "mkv", "avc1"),
])
def test_the_name_of_the_video_in_an_mp4(tmp_path, encoder, source, expected):
    video, dub, out = (str(tmp_path / n) for n in (f"v.{source}", "d.wav", "o.mp4"))
    make = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i"]
    subprocess.run([*make, "testsrc=s=320x180:r=25:d=1", "-pix_fmt", "yuv420p", "-c:v", encoder, video], check=True)
    subprocess.run([*make, "sine=d=1", dub], check=True)
    Exporter(FFTools("ffmpeg", "ffprobe")).export(
        SyncProfile(video_path=video, audio_path=dub, export=ExportSettings(container="mp4")), out)
    assert tag(out) == expected
    subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", out, "-f", "null", "-"], check=True)     # it opens
