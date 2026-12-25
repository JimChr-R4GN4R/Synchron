"""Each hardware encoder gets the video quality in an option that it has."""
from __future__ import annotations

import pytest

from synchron.core import video_processor
from synchron.core.ffmpeg_utils import FFTools
from synchron.core.video_processor import Exporter
from synchron.models import ExportSettings


@pytest.mark.parametrize("encoder, crf, args", [
    ("h264_nvenc", "20", ["-cq", "20", "-b:v", "0"]),
    ("h264_videotoolbox", "20", ["-q:v", "65"]),
    ("h264_videotoolbox", "51", ["-q:v", "11"]),
    ("h264_qsv", "0", ["-global_quality", "1"]),            # 0 would mean: not set
    ("h264_amf", "20", ["-rc", "cqp", "-qp_i", "20", "-qp_p", "20", "-qp_b", "20"]),
])
def test_the_quality_reaches_the_encoder(monkeypatch, encoder, crf, args):
    monkeypatch.setattr(video_processor, "pick_hwaccel", lambda *_: encoder)
    ex = ExportSettings(transcode_video=True, video_quality=crf)
    made = Exporter(FFTools("ffmpeg", "ffprobe"))._video_args(ex, "v.mkv")
    assert made == ["-vf", f"{video_processor._EVEN_SIZE},format=yuv420p|nv12", "-c:v", encoder, *args]


@pytest.mark.parametrize("encoder, args", [
    ("h264_nvenc", ["-cq", "20", "-b:v", "0"]), ("h264_videotoolbox", ["-q:v", "65"]),
    ("h264_qsv", ["-global_quality", "20"]), ("h264_amf", ["-rc", "cqp", "-qp_i", "20", "-qp_p", "20"]),
])
def test_hdr_goes_to_the_hevc_encoder(monkeypatch, encoder, args):
    monkeypatch.setattr(video_processor, "pick_hwaccel", lambda *_: encoder)
    monkeypatch.setattr(video_processor.codecs, "probe_video", lambda *_: {"vcodec": "hevc", "hdr": True})
    ex = ExportSettings(container="mp4", transcode_video=True)
    made = Exporter(FFTools("ffmpeg", "ffprobe"))._video_args(ex, "v.mkv")
    assert made[2:] == ["-tag:v", "hvc1", "-c:v", encoder.replace("h264", "hevc"), "-profile:v", "main10", *args]
