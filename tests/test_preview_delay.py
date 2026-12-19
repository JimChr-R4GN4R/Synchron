"""Preview of a dub whose sound starts later inside its file (e.g. a video used as the dub)."""
from __future__ import annotations

from types import SimpleNamespace

from synchron.ui import cuts as C
from synchron.ui.window import MainWindow


def preview_cmd(monkeypatch, cuts):
    seen = {}
    monkeypatch.setattr(C, "run", lambda cmd: seen.setdefault("cmd", cmd))
    C.make_preview("ffmpeg", "dub.mp4", cuts, 1.0, "out.wav")
    return seen["cmd"][seen["cmd"].index("-filter_complex") + 1]


def test_preview_starts_at_the_first_sample(monkeypatch):
    fc = preview_cmd(monkeypatch, [{"src": 2.3, "gap_ms": 1000}])
    assert fc.startswith("[0:a]asetpts=N/SR/TB[d];[d]asplit=2")
    fc = preview_cmd(monkeypatch, [])
    assert fc == "[0:a]asetpts=N/SR/TB[d];[d]anull[p]"


def window(delay, preview_file=None, tempo=1.0, latency=0):
    return SimpleNamespace(latency=SimpleNamespace(value=lambda: latency),
                           dub_detail={"delay": delay}, _preview_audio=preview_file,
                           _plan=lambda: SimpleNamespace(tempo=tempo))


def test_player_offset_makes_up_for_the_delay():
    # the player plays the dub file itself: start it 500 ms earlier
    assert MainWindow._preview_offset(window(0.5), 300) == -200
    assert MainWindow._preview_offset(window(0.5, tempo=0.5, latency=20), 300) == 300 - 20 - 1000
    # a preview file already starts at the first sample; a dub without delay is unchanged
    assert MainWindow._preview_offset(window(0.5, preview_file="p.wav"), 300) == 300
    assert MainWindow._preview_offset(window(0.0), 300) == 300
