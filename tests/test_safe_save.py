"""A save that fails, e.g. on a full disk, leaves the project that was there."""
from __future__ import annotations

import os

import pytest

from synchron.models import SyncProfile
from synchron.persistence.project_store import load_profile, save_profile


def test_a_failed_save_keeps_the_old_project(tmp_path, monkeypatch):
    path = tmp_path / "έργο.synchronproj"
    save_profile(SyncProfile(video_path="old.mkv"), path)

    def full(_):
        raise OSError(28, "No space left on device")
    with monkeypatch.context() as m:
        m.setattr(os, "fsync", full)
        with pytest.raises(OSError):
            save_profile(SyncProfile(video_path="new.mkv"), path)
    assert load_profile(path).video_path == "old.mkv" and os.listdir(tmp_path) == [path.name]
    save_profile(SyncProfile(video_path="new.mkv"), path)
    assert load_profile(path).video_path == "new.mkv" and os.listdir(tmp_path) == [path.name]
