"""A preview that isn't needed any more is stopped, and leaves no file behind."""
from __future__ import annotations

import subprocess

import pytest

from synchron.ui.cuts import CutPreviewWorker


@pytest.mark.parametrize("stop", [False, True])
def test_a_stopped_preview_says_nothing_and_leaves_no_file(tmp_path, stop):
    dub, out, said = str(tmp_path / "d.wav"), tmp_path / "p.wav", []
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=d=2", dub], check=True)
    w = CutPreviewWorker("ffmpeg", dub, [{"src": 1.0, "gap_ms": 100}], 1.0, str(out), 1)
    w.done.connect(lambda *_: said.append("done"))
    w.failed.connect(said.append)
    if stop:
        w.stop()
    w.run()
    assert (said, out.exists()) == (([], False) if stop else (["done"], True))
