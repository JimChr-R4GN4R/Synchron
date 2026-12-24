"""The video's fps is the one its frames are timed for, not an average that missing frames pull down."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from synchron.core import video_processor
from synchron.core.video_processor import probe


@pytest.mark.parametrize("nominal, average, expected", [
    ("24000/1001", "27969075/1171048", 23.976),     # a real film with ~480 frames missing: average 23.884
    ("24000/1001", "24000/1001", 23.976),
    ("50/1", "25/1", 25.0),                         # interlaced: the nominal rate counts fields
    ("90000/1", "24000/1001", 23.976),              # the nominal rate is only the clock of the file
    ("0/0", "25/1", 25.0),
    ("25/1", "0/0", 25.0)])
def test_fps(monkeypatch, nominal, average, expected):
    stream = {"codec_type": "video", "r_frame_rate": nominal, "avg_frame_rate": average}
    monkeypatch.setattr(video_processor, "ffprobe_json",
                        lambda *a: {"streams": [stream], "format": {"duration": "5204.66"}})
    assert probe(SimpleNamespace(ffprobe="ffprobe"), "film.mp4").fps == pytest.approx(expected, abs=0.001)
