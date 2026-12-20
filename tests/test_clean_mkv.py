"""MKV output without ffmpeg's signature tags: the only tag left says the dub was made with Synchron."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from synchron.core import codecs as C
from synchron.core.video_processor import Exporter, _clean_mkv_args, program_name
from synchron.core.ffmpeg_utils import FFTools
from synchron.models import ExportSettings, SyncProfile, SyncSettings

FFMPEG, FFPROBE = shutil.which("ffmpeg"), shutil.which("ffprobe")
ME = program_name()


def profile(video="v.mkv", dub="d.ac3", **export):
    return SyncProfile(video_path=video, audio_path=dub, sync=SyncSettings(offset_ms=300),
                       export=ExportSettings(**export))


def build(container, **kw):
    ex = Exporter(FFTools(FFMPEG or "ffmpeg", FFPROBE or "ffprobe"), stretch_backend="ffmpeg")
    out = "out." + container
    return ex._build_base_command(profile(container=container, **kw.pop("export", {})), out, None, **kw)


def test_program_name():
    from synchron import __version__
    assert ME == "Synchron " + ".".join(__version__.split(".")[:2]) and ME.count(".") == 1


def test_mkv_command_has_no_ffmpeg_signature():
    for kw in ({}, {"audio": C.AudioOut(copy=True, shift_ms=300)},
               {"audio": C.AudioOut(copy=False, encoder="ac3", args=["-b:a:0", "640k"])}):
        cmd = build("mkv", **kw)
        i = cmd.index("-progress")
        assert cmd[i - len(_clean_mkv_args(False)):i] == _clean_mkv_args(False)
        assert f"encoder={ME}" in cmd and "-metadata:s:v:0" not in cmd


def test_mkv_with_video_reencoded_names_synchron_on_the_video_too():
    cmd = build("mkv", export={"transcode_video": True})
    i = cmd.index(f"encoder={ME}", cmd.index("-metadata:s:v:0"))
    assert cmd[i - 1] == "-metadata:s:v:0"


def test_mp4_is_unchanged():
    cmd = build("mp4", export={"keep_original_audio": True})
    assert "+bitexact" not in cmd and not any(a.startswith("encoder=") for a in cmd)


def tags(path):
    out = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format_tags:stream_tags", "-of", "json",
                          str(path)], capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    return ({k.upper(): v for k, v in d.get("format", {}).get("tags", {}).items()},
            [{k.upper(): v for k, v in s.get("tags", {}).items()} for s in d["streams"]])


@pytest.mark.skipif(not (FFMPEG and FFPROBE), reason="needs ffmpeg")
@pytest.mark.parametrize("copy", [False, True])
def test_real_mkv_has_only_the_synchron_tag(tmp_path, copy):
    v, d = tmp_path / "v.mkv", tmp_path / "d.ac3"
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=160x120:r=25",
                    "-f", "lavfi", "-i", "sine=r=48000", "-t", "3", "-c:v", "mpeg4", "-c:a", "aac", "-fflags",
                    "+bitexact", str(v)], check=True)
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=300:r=48000", "-t", "3",
                    "-c:a", "ac3", str(d)], check=True)
    ex = Exporter(FFTools(FFMPEG, FFPROBE), stretch_backend="ffmpeg")
    audio = (C.AudioOut(copy=True, shift_ms=300) if copy
             else C.AudioOut(copy=False, encoder="ac3", args=["-b:a:0", "192k"]))
    out = tmp_path / "out.mkv"
    cmd = ex._build_base_command(profile(str(v), str(d), container="mkv", keep_original_audio=True),
                                 str(out), None, audio=audio)
    subprocess.run(cmd, check=True, capture_output=True)
    glob, streams = tags(out)
    # ffprobe shows the file's writing application as ENCODER: with +bitexact a bare "Lavf" (no version)
    # and no global ENCODER tag (MKVToolNix: no global tags)
    assert glob.get("ENCODER") in (None, "Lavf"), glob
    dub = streams[1]
    assert dub["ENCODER"] == ME and dub["_STATISTICS_TAGS"] == "DURATION" and "DURATION" in dub
    assert dub["TITLE"] == "Dubbed"
    assert not any(v.startswith(("Lavf", "Lavc")) for s in streams for v in s.values()), streams
