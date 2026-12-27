"""An MP4 that has its cover before the video: the export takes the video."""
from __future__ import annotations

import shutil
import subprocess

import pytest

from synchron.core.ffmpeg_utils import FFTools
from synchron.core.video_processor import Exporter, probe
from synchron.models import ExportSettings, SyncProfile

TOOLS = FFTools("ffmpeg", "ffprobe")


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_the_film_is_exported_and_not_the_cover(tmp_path):
    video, dub, out = tmp_path / "v.mp4", str(tmp_path / "d.wav"), str(tmp_path / "o.mp4")
    make = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i"]
    subprocess.run([*make, "testsrc=s=320x180:r=25:d=1", "-f", "lavfi", "-i", "color=s=64x64:d=0.04", "-map", "0",
                    "-map", "1", "-c:v:0", "mpeg4", "-c:v:1", "mjpeg", "-pix_fmt:v:1", "yuvj420p",
                    "-disposition:v:1", "attached_pic", str(video)], check=True)
    data = video.read_bytes()
    index = data.rindex(b"moov")
    track, cover = data.index(b"trak", index) - 4, data.index(b"udta", index) - 4       # ffmpeg writes the cover last
    end = cover + int.from_bytes(data[cover:cover + 4])
    video.write_bytes(data[:track] + data[cover:end] + data[track:cover] + data[end:])
    subprocess.run([*make, "sine=d=1", dub], check=True)
    Exporter(TOOLS).export(SyncProfile(video_path=str(video), audio_path=dub, export=ExportSettings()), out)
    assert probe(TOOLS, out).width == 320
