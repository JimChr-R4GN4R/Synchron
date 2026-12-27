"""Speed changes: Rubberband renders them beforehand when installed, otherwise atempo inside the export."""
from __future__ import annotations

import pytest

from synchron.core import codecs as C
from synchron.core import video_processor as V
from synchron.core.ffmpeg_utils import FFTools
from synchron.models import ExportSettings, SyncProfile, SyncSettings


@pytest.fixture
def run(monkeypatch):
    """Export with faked probes; returns (ffmpeg command, files Rubberband was asked to write)."""
    monkeypatch.setattr(C, "probe_audio", lambda path, ffprobe, track=0: {
        "codec": "ac3", "profile": "", "bitrate": 192000, "channels": 2, "layout": "stereo",
        "rate": 48000, "delay": 0.0})
    monkeypatch.setattr(C, "probe_video", lambda path, ffprobe, track=0: {"vcodec": "h264", "audio": [], "subs": []})

    def go(backend, rubberband, rb_fails=False, cuts=()):
        calls, cmds = [], []

        def fake_rb(src, dst, tempo):
            calls.append(dst)
            go.read = src
            if rb_fails:
                raise RuntimeError("soundfile can't read this format")
        monkeypatch.setattr(V, "rubberband_available", lambda: rubberband)
        monkeypatch.setattr(V, "stretch_rubberband", fake_rb)
        ex = V.Exporter(FFTools("ffmpeg", "ffprobe"), stretch_backend=backend)
        monkeypatch.setattr(ex, "_run_with_progress", lambda cmd, cb, total, size: cmds.append(cmd))
        go.prepared = []
        monkeypatch.setattr(ex, "_run", go.prepared.append)
        prof = SyncProfile(video_path="v.mkv", audio_path="d.ac3",
                           sync=SyncSettings(enable_time_stretch=True, stretch_factor=1.04, cuts=list(cuts)),
                           export=ExportSettings(container="mkv", audio_codec="auto"))
        monkeypatch.setattr(V.os, "replace", lambda *_: None)       # there is no file: ffmpeg doesn't run
        ex.export(prof, "o.mkv")
        return cmds[0], calls
    return go


def test_without_rubberband_the_speed_is_done_in_the_export(run):
    cmd, calls = run("auto", rubberband=False)
    assert calls == []                                    # no intermediate WAV
    assert "atempo=1.040000" in cmd[cmd.index("-filter_complex") + 1]
    assert cmd[cmd.index("-i", cmd.index("-i") + 1) + 1] == "d.ac3"


def test_rubberband_renders_beforehand(run):
    cmd, calls = run("auto", rubberband=True)
    assert len(calls) == 1 and calls[0].endswith("stretched.wav")
    assert calls[0] in cmd and "atempo" not in cmd[cmd.index("-filter_complex") + 1]
    assert run.read == "d.ac3" and not run.prepared


@pytest.mark.parametrize("fails", [False, True])
def test_the_cuts_are_made_once_with_rubberband_too(run, fails):
    """It reads a file, so there they are made beforehand."""
    cmd, _ = run("auto", rubberband=True, rb_fails=fails, cuts=[{"src": 4.0, "gap_ms": 500.0}])
    prepared, = run.prepared
    assert "concat" in prepared[prepared.index("-filter_complex") + 1] and prepared[-1] == run.read
    dub_filter = cmd[cmd.index("-filter_complex") + 1]
    assert ("concat" in dub_filter) == ("atempo" in dub_filter) == fails


def test_rubberband_failure_falls_back_to_atempo(run):
    cmd, calls = run("rubberband", rubberband=True, rb_fails=True)
    assert len(calls) == 1 and "atempo=1.040000" in cmd[cmd.index("-filter_complex") + 1]


def test_ffmpeg_backend_never_uses_rubberband(run):
    cmd, calls = run("ffmpeg", rubberband=True)
    assert calls == [] and "atempo=" in cmd[cmd.index("-filter_complex") + 1]
