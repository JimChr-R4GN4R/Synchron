"""An AC3 dub that is encoded again is as loud as the original: its instructions for quieter playback aren't followed."""
from __future__ import annotations

import shutil
import subprocess

import numpy as np
import pytest

from synchron.core.audio_processor import decode_mono
from synchron.core.ffmpeg_utils import FFTools
from synchron.core.video_processor import Exporter
from synchron.models import ExportSettings, SyncProfile, SyncSettings

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")

FRAME = 768                 # bytes, at 192 kbit/s
DYNRNG = 67                 # the bit of a mono frame that says whether an instruction follows


def ask_for_6_db_less(ac3: bytes) -> bytes:
    """ffmpeg can't write the instruction (dynrng), so it is put into each frame."""
    out = b""
    for at in range(0, len(ac3), FRAME):
        bits = "".join(f"{b:08b}" for b in ac3[at:at + FRAME])
        bits = bits[:DYNRNG] + "1" + "11100000" + bits[DYNRNG + 1:-8]
        out += int(bits, 2).to_bytes(FRAME, "big")
    return out


@pytest.mark.parametrize("sync", [SyncSettings(enable_time_stretch=True, stretch_factor=1.04),
                                  SyncSettings(cuts=[{"src": 2.0, "gap_ms": 100.0}])], ids=["speed", "cuts"])
def test_the_export_is_as_loud_as_the_original(tmp_path, sync):
    video, dub, out = (str(tmp_path / n) for n in ("v.mkv", "d.ac3", "o.wav"))
    make = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i"]
    subprocess.run([*make, "testsrc=s=64x36:r=25:d=4", "-c:v", "mpeg4", video], check=True)
    ac3 = subprocess.run([*make, "aevalsrc=0.5*sin(2*PI*300*t):s=48000:d=4", "-c:a", "ac3", "-b:a", "192k", "-f", "ac3",
                          "-"], check=True, capture_output=True).stdout
    with open(dub, "wb") as f:
        f.write(ask_for_6_db_less(ac3))
    assert np.abs(decode_mono("ffmpeg", dub)).max() < 0.3               # the instruction is there
    Exporter(FFTools("ffmpeg", "ffprobe"), stretch_backend="ffmpeg").export(
        SyncProfile(video_path=video, audio_path=dub, sync=sync, export=ExportSettings(container="wav")), out)
    assert np.abs(decode_mono("ffmpeg", out)).max() == pytest.approx(0.5, abs=0.03)
