"""The parts of the dub between its cuts: where they are, moving them one by one, what is heard where they overlap."""
from __future__ import annotations

import math
import shutil
import subprocess

import numpy as np
import pytest

from synchron.core import cuts as P
from synchron.core.audio_processor import decode_mono
from synchron.models import SyncSettings

A_B_C = [{"src": 10.0, "gap_ms": 0.0}, {"src": 20.0, "gap_ms": 0.0}]      # three parts of 10 s


def starts(cuts, tempo=1.0, dur=30.0):
    return [round(p.start, 3) for p in P.place_parts(cuts, tempo, dur)]


def move(index, ms, cuts=A_B_C, offset=0.0, tempo=1.0, **kw):
    return P.move_part(cuts, offset, index, ms, tempo, 30.0, **kw)


# ------------------------------------------------------------------ the cuts
def test_clean_cuts_sorts_merges_and_drops():
    cuts = [{"src": 5, "gap_ms": 100}, {"src": 2, "gap_ms": 0}, {"src": 5.0001, "gap_ms": 50},
            {"src": 0, "gap_ms": 10}, {"src": 99, "gap_ms": 10}]
    assert P.clean_cuts(cuts, dub_duration=60) == [{"src": 2.0, "gap_ms": 0.0}, {"src": 5.0, "gap_ms": 150.0}]


def test_active_cuts():
    assert P.active_cuts([{"src": 2, "gap_ms": 0}]) == []
    assert len(P.active_cuts([{"src": 2, "gap_ms": 0}, {"src": 5, "gap_ms": 9}])) == 2
    assert P.active_cuts([{"src": 2, "gap_ms": 0, "muted": True}]) == [{"src": 2.0, "gap_ms": 0.0, "muted": True}]


def test_cut_segments_insert_and_remove():
    assert P.cut_segments([{"src": 4, "gap_ms": 500}], 1.0) == [(0.0, 4.0, 0.5), (4.0, None, 0.0)]
    assert P.cut_segments([{"src": 4, "gap_ms": -500}], 1.0) == [(0.0, 4.0, 0.0), (4.5, None, 0.0)]
    # gaps are video time: at tempo 2 the dub runs twice as fast, so 1 s of video = 2 s of dub
    assert P.cut_segments([{"src": 4, "gap_ms": 1000}], 2.0) == [(0.0, 4.0, 2.0), (4.0, None, 0.0)]


@pytest.mark.parametrize("last", [2000, 0])
def test_removal_stops_at_next_cut_and_is_reported(last):
    # -30 s at 10 s with a cut at 20 s: removes 10 s (to the next cut) and keeps that cut's gap
    cuts = [{"src": 10, "gap_ms": -30000}, {"src": 20, "gap_ms": last}]
    assert [p.gap for p in P.place_parts(cuts, 1.0)] == [0.0, -10.0, last / 1000]
    assert P.cut_segments(P.active_cuts(cuts), 1.0) == [(0.0, 10.0, last / 1000), (20.0, None, 0.0)]
    assert P.clipped_cuts(cuts, 1.0) == [1]
    assert P.clipped_cuts([{"src": 50, "gap_ms": -20000}], 1.0, dub_duration=60) == [1]
    assert P.clipped_cuts([{"src": 10, "gap_ms": -500}], 1.0, dub_duration=60) == []


def test_cut_filter_shape():
    f = P.cut_filter([{"src": 4, "gap_ms": 500}], 1.0)
    assert f.startswith("[0:a]asplit=2[c0][c1];")
    assert "apad=pad_dur=0.500000" in f and f.endswith("concat=n=2:v=0:a=1[out]")


def test_a_silent_part_is_saved():
    cuts = [{"src": 0.0, "gap_ms": 0.0, "muted": True}, {"src": 5.0, "gap_ms": 9.0}]
    assert SyncSettings.from_dict(SyncSettings(cuts=cuts).to_dict()).cuts == cuts


# ------------------------------------------------------------------ moving
@pytest.mark.parametrize("tempo", [1.0, 0.95904])
@pytest.mark.parametrize("index, ms", [(1, 3000), (1, -3000), (2, 4000), (2, -4000)])
def test_only_that_part_moves(index, ms, tempo):
    cuts, offset = move(index, ms, tempo=tempo)
    expected = [0.0, 10.0, 20.0]
    expected[index] += ms / 1000 * tempo
    assert offset == 0 and starts(cuts, tempo) == pytest.approx(expected, abs=0.002)


def test_the_first_part_moves_with_the_offset_and_the_others_stay():
    cuts, offset = move(0, -1500, offset=200.0)
    assert offset == -1300
    assert [offset / 1000 + s for s in starts(cuts)] == pytest.approx([-1.3, 10.2, 20.2])


def test_with_everything_after_it():
    assert starts(move(1, 3000, with_rest=True)[0]) == [0, 13, 23]
    assert move(0, 3000, with_rest=True) == (A_B_C, 3000)


def test_the_earlier_part_is_heard_where_two_overlap():
    cuts, _ = move(1, 3000)
    assert [p.hidden for p in P.place_parts(cuts, 1.0, 30.0)] == [0, 0, 3]
    assert P.cut_segments(cuts, 1.0) == [(0.0, 10.0, 3.0), (10.0, 20.0, 0.0), (23.0, None, 0.0)]
    back, _ = move(1, -3000, cuts)
    assert back == A_B_C                                    # nothing is lost


@pytest.mark.parametrize("index, ms", [(1, -60000), (1, 60000), (0, 60000), (2, -60000)])
def test_every_part_stays_heard_and_in_order(index, ms):
    parts = P.place_parts(move(index, ms)[0], 1.0, 30.0)
    assert all(p.length - p.hidden >= P.MIN_HEARD - 1e-3 for p in parts)
    assert [p.start for p in parts] == sorted(p.start for p in parts)


def test_it_snaps_to_its_neighbours():
    cuts, _ = move(1, 3000)
    assert starts(move(1, -2950, cuts, snap_ms=100)[0]) == [0, 10, 20]
    assert starts(move(1, -2850, cuts, snap_ms=100)[0]) == [0, 10.15, 20]


# ------------------------------------------------------------------ deleting a part
@pytest.mark.parametrize("index, segments", [
    (0, [(0.0, 0.0, 10.0), (10.0, 20.0, 0.0), (20.0, None, 0.0)]),
    (1, [(0.0, 10.0, 10.0), (20.0, None, 0.0)]),
    (2, [(0.0, 10.0, 0.0), (10.0, 20.0, 0.0)])])
def test_a_deleted_part_leaves_silence_and_comes_back(index, segments):
    cuts = P.mute_part(A_B_C, index, True, 1.0, 30.0)
    assert P.cut_segments(cuts, 1.0) == segments and starts(cuts) == [0, 10, 20]
    assert P.mute_part(cuts, index, False, 1.0, 30.0) == A_B_C


def test_a_deleted_part_covers_nothing():
    cuts, _ = move(1, 3000)
    cuts = P.mute_part(cuts, 1, True, 1.0, 30.0)
    assert P.cut_segments(cuts, 1.0) == [(0.0, 10.0, 10.0), (20.0, None, 0.0)]
    cuts, _ = move(2, -9000, cuts)                          # into the place of the deleted one
    assert starts(cuts)[2] == 11


def test_not_when_nothing_would_be_left():
    cuts = [{"src": 10.0, "gap_ms": 0.0}]
    one = P.mute_part(cuts, 0, True, 1.0, 30.0)
    assert P.mute_part(one, 1, True, 1.0, 30.0) is None
    cuts = [{"src": 20.0, "gap_ms": 0.0}, {"src": 22.0, "gap_ms": 0.0}]     # 20 s, 2 s, 8 s
    gone = P.mute_part(cuts, 0, True, 1.0, 30.0)
    moved, _ = move(1, -15000, gone)                        # the short one is where the first was
    assert P.mute_part(moved, 0, False, 1.0, 30.0) is None


def test_another_speed_keeps_the_place_of_a_deleted_part():
    cuts = P.mute_part(A_B_C, 1, True, 1.0, 30.0)
    assert starts(cuts, 0.9) == [0, 10, 20]


# ------------------------------------------------------------------ the list
def test_gap_and_join():
    assert starts(P.set_gap(A_B_C, 1, 500, 1.0, 30.0)) == [0, 10.5, 20.5]
    assert P.join_part(A_B_C, 1) == A_B_C[1:]
    silent = P.mute_part(A_B_C, 0, True, 1.0, 30.0)
    assert [c["src"] for c in P.join_part(silent, 2)] == [0.0, 10.0]


# ------------------------------------------------------------------ the sound
@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
@pytest.mark.parametrize("change", ["overlap", "first", "last", "middle"])
def test_what_ffmpeg_makes(tmp_path, change):
    """Three parts with a loudness of their own; every second of the result is the one that ``place_parts`` says."""
    src, out = str(tmp_path / "d.wav"), str(tmp_path / "o.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "aevalsrc='sin(2*PI*440*t)*(0.2+0.3*floor(t/10))':d=30:s=8000", src], check=True)
    cuts = move(1, 3000)[0] if change == "overlap" else \
        P.mute_part(A_B_C, {"first": 0, "middle": 1, "last": 2}[change], True, 1.0, 30.0)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-filter_complex", P.cut_filter(cuts, 1.0),
                    "-map", "[out]", out], check=True)
    heard = decode_mono("ffmpeg", out, 8000)
    parts = P.place_parts(cuts, 1.0, 30.0)
    for t in np.arange(0.5, len(heard) / 8000, 1.0):
        loud = next((0.2 + 0.3 * p.index for p in parts if p.heard and p.start + p.hidden <= t < p.stop), 0.0)
        got = float(np.abs(heard[int((t - 0.05) * 8000):int((t + 0.05) * 8000)]).max())
        assert got == pytest.approx(loud, abs=0.02), t
    assert len(heard) / 8000 == pytest.approx(max(p.stop for p in parts if p.heard), abs=0.01)
    assert math.isfinite(parts[-1].stop)
