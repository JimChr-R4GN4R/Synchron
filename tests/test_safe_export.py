"""An export gets its name only when it is complete: a failed one leaves nothing, and keeps the file it would replace."""
from __future__ import annotations

import os
import sys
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


def refused(monkeypatch, profile: SyncProfile, out: Path, error: type[Exception]) -> None:
    """The export stops before ffmpeg starts, and the file stays."""
    monkeypatch.setattr(codecs, "export", lambda *_: pytest.fail("it started"))
    with pytest.raises(error):
        Exporter(FFTools("ffmpeg", "ffprobe")).export(profile, str(out))
    assert out.read_text() == "old" and os.listdir(out.parent) == [out.name]


@pytest.mark.parametrize("source", ["video_path", "audio_path"])
def test_the_film_and_the_dub_are_never_replaced(tmp_path, monkeypatch, source):
    """The classic interface doesn't check it."""
    film = tmp_path / "film.mkv"
    film.write_text("old")
    refused(monkeypatch, SyncProfile(**{source: str(film)}), film, ValueError)


@pytest.mark.skipif(sys.platform != "win32", reason="other systems can replace a file that is in use")
def test_an_older_export_in_use_is_noticed_at_the_start(tmp_path, monkeypatch):
    out = tmp_path / "film.mkv"
    out.write_text("old")
    with out.open("rb"):
        refused(monkeypatch, SyncProfile(), out, PermissionError)
