"""An export gets its name only when it is complete: a failed one leaves nothing, and keeps the file it would replace."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from synchron.core import codecs
from synchron.core.ffmpeg_utils import ExportCancelled, FFmpegError, FFTools
from synchron.core.video_processor import Exporter
from synchron.models import SyncProfile


@pytest.mark.parametrize("before", ["old", None])
@pytest.mark.parametrize("problem", [None, FFmpegError("No space left on device"), ExportCancelled("stopped")])
def test_only_a_complete_export_replaces_the_old_one(tmp_path, monkeypatch, before, problem):
    out = tmp_path / "ταινία.mkv"
    if before:
        out.write_text(before)

    def ffmpeg(_exporter, _profile, output, *_):
        assert Path(output).suffix == ".mkv" and Path(output).parent == tmp_path
        Path(output).write_text("new")
        if problem:
            raise problem
    monkeypatch.setattr(codecs, "export", ffmpeg)
    exporter = Exporter(FFTools("ffmpeg", "ffprobe"))
    if problem:
        with pytest.raises(type(problem)):
            exporter.export(SyncProfile(), str(out))
        assert (out.read_text() if out.exists() else None) == before
    else:
        assert exporter.export(SyncProfile(), str(out)) == str(out) and out.read_text() == "new"
    assert len(os.listdir(tmp_path)) == int(out.exists())
