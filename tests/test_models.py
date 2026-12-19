"""Cuts and copy-only live in the profile and survive saving / loading."""
from __future__ import annotations

from synchron.models import ExportSettings, SyncProfile, SyncSettings
from synchron.persistence import project_store as ps


def test_cuts_round_trip(tmp_path):
    prof = SyncProfile(video_path="v.mp4", audio_path="d.ac3",
                       sync=SyncSettings(offset_ms=120, cuts=[{"src": 12.5, "gap_ms": -300}]),
                       export=ExportSettings(copy_offset_only=False))
    path = ps.save_profile(prof, tmp_path / "p")
    back = ps.load_profile(path)
    assert back.sync.cuts == [{"src": 12.5, "gap_ms": -300.0}]
    assert back.export.copy_offset_only is False


def test_old_files_load_with_defaults():
    s = SyncSettings.from_dict({"offset_ms": 10, "unknown_key": 1})
    e = ExportSettings.from_dict({"container": "mkv"})
    assert s.cuts == [] and e.copy_offset_only is True


def test_bad_cut_entries_are_skipped():
    s = SyncSettings.from_dict({"cuts": [{"src": "3", "gap_ms": "100"}, {"gap_ms": 5}, "x"]})
    assert s.cuts == [{"src": 3.0, "gap_ms": 100.0}]
