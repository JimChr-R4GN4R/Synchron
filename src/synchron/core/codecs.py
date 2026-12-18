"""Audio codecs, channel layouts, cuts and the export decisions.

Used by :class:`synchron.core.video_processor.Exporter`:

* choose the dub's audio codec ("same as dub" or a specific encoder), copy the dub untouched when
  only the offset changes (like a delay in MKVToolNix), fall back to another encoder if one refuses;
* 5.1 / 7.1: keep every channel in place, or make a proper 5.1 / stereo when a codec can't hold them;
* cuts: split the dub and insert / remove time at chosen points (for long pauses / black screens);
* the video file: keep every original audio track and the subtitles, refuse what MP4 can't hold;
* re-encode the video on the CPU if the hardware encoder won't open.
"""
from __future__ import annotations

import dataclasses
import json
import logging
import shutil
import subprocess
import sys
from dataclasses import dataclass

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Codec:
    key: str          # stored in ExportSettings.audio_codec / presets
    label: str        # shown in the menu
    encoder: str      # ffmpeg encoder
    short: str        # short name for the info line
    lossless: bool = False
    mp4: str = "ok"   # "ok" | "exp" (experimental, few players) | "no"
    strict: bool = False
    rates: tuple = ()          # allowed kbps (snap to nearest), empty = any
    max_kbps: int = 0          # clamp, 0 = none
    extra: tuple = ()          # extra ffmpeg output args (e.g. AAC profile)
    family: str = ""           # menu grouping
    apple: bool = False        # CoreAudio encoder: Apple snaps bitrate itself
    windows: bool = False      # Windows-only encoder (Media Foundation)
    min_kbps: int = 0          # lowest bitrate the encoder takes (0 = 32k)


AC3_RATES = (32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384, 448, 512, 576, 640)
MP3_RATES = (32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
MP2_RATES = (32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384)
MF_AAC_RATES = (96, 128, 160, 192)  # the only bitrates the Windows AAC encoder accepts

CODECS = [
    # AAC
    Codec("aac-at", "AAC-LC · Apple CoreAudio (best AAC)", "aac_at", "AAC-LC (CoreAudio)",
          family="aac", apple=True),  # LC is aac_at's default; no explicit profile
    Codec("aac-forced", "AAC-LC · FFmpeg", "aac", "AAC-LC (FFmpeg)", family="aac"),
    Codec("aac-mf", "AAC-LC · Windows Media Foundation", "aac_mf", "AAC-LC (Windows MF)",
          rates=MF_AAC_RATES, extra=("-ar:a:0", "48000"), family="aac", windows=True),
    Codec("aac-he", "HE-AAC · Apple CoreAudio (low bitrate)", "aac_at", "HE-AAC (CoreAudio)",
          extra=("-profile:a:0", "aac_he"), family="aac", apple=True),
    Codec("aac-hev2", "HE-AAC v2 · Apple CoreAudio (stereo, very low bitrate)", "aac_at", "HE-AACv2 (CoreAudio)",
          extra=("-profile:a:0", "aac_he_v2"), family="aac", apple=True),
    Codec("aac-ld", "AAC-LD · Apple CoreAudio (low delay, few players)", "aac_at", "AAC-LD (CoreAudio)",
          extra=("-profile:a:0", "aac_ld"), family="aac", apple=True),
    Codec("aac-eld", "AAC-ELD · Apple CoreAudio (low delay, few players)", "aac_at", "AAC-ELD (CoreAudio)",
          extra=("-profile:a:0", "aac_eld"), family="aac", apple=True),
    # Dolby / DTS
    Codec("eac3", "E-AC3 (Dolby Digital Plus)", "eac3", "E-AC3", max_kbps=6144, family="dolby"),
    Codec("ac3", "AC3 (Dolby Digital)", "ac3", "AC3", rates=AC3_RATES, family="dolby"),
    Codec("ac3-fixed", "AC3 (Dolby Digital) · fixed-point encoder", "ac3_fixed", "AC3 (fixed)",
          rates=AC3_RATES, family="dolby"),
    Codec("truehd", "Dolby TrueHD (lossless)", "truehd", "TrueHD", lossless=True, mp4="exp", strict=True,
          family="dolby"),
    Codec("dts", "DTS", "dca", "DTS", strict=True, max_kbps=3840, family="dolby"),
    # MPEG
    Codec("mp3", "MP3 (LAME)", "libmp3lame", "MP3", rates=MP3_RATES, family="mpeg"),
    Codec("mp2", "MP2", "mp2", "MP2", rates=MP2_RATES, family="mpeg"),
    Codec("mp2-fixed", "MP2 · fixed-point encoder", "mp2fixed", "MP2 (fixed)", rates=MP2_RATES, family="mpeg"),
    # Open codecs
    Codec("opus", "Opus (libopus)", "libopus", "Opus", max_kbps=510, family="open"),
    Codec("opus-native", "Opus · FFmpeg native (experimental)", "opus", "Opus (native)", strict=True,
          max_kbps=510, family="open"),
    Codec("vorbis", "Vorbis (libvorbis)", "libvorbis", "Vorbis", mp4="exp", max_kbps=480, family="open"),
    # Lossless
    Codec("flac", "FLAC (lossless)", "flac", "FLAC", lossless=True, family="lossless"),
    Codec("alac", "ALAC (lossless) · FFmpeg", "alac", "ALAC", lossless=True, family="lossless"),
    Codec("alac-at", "ALAC (lossless) · Apple CoreAudio", "alac_at", "ALAC (CoreAudio)", lossless=True,
          family="lossless", apple=True),
    Codec("wavpack", "WavPack (lossless, MKV only)", "wavpack", "WavPack", lossless=True, mp4="no",
          family="lossless"),
    Codec("tta", "TTA (lossless, MKV only)", "tta", "TTA", lossless=True, mp4="no", family="lossless"),
    # Uncompressed
    Codec("pcm16", "PCM 16-bit (uncompressed)", "pcm_s16le", "PCM 16-bit", lossless=True, mp4="exp", family="pcm"),
    Codec("pcm24", "PCM 24-bit (uncompressed)", "pcm_s24le", "PCM 24-bit", lossless=True, mp4="no", family="pcm"),
    Codec("pcm32f", "PCM 32-bit float (uncompressed)", "pcm_f32le", "PCM 32-bit float", lossless=True, mp4="exp",
          family="pcm"),
]
BY_KEY = {c.key: c for c in CODECS}
AUTO_LABEL = "Same as dub (auto)"

# Codec of the dub (ffprobe name) -> our codec, for "same codec" re-encoding.
FROM_DUB = {
    "aac": "aac-at", "eac3": "eac3", "ac3": "ac3", "dts": "dts", "truehd": "truehd",
    "mp3": "mp3", "mp2": "mp2", "opus": "opus", "vorbis": "vorbis", "flac": "flac",
    "alac": "alac", "wavpack": "wavpack", "tta": "tta",
}
# What MP4 accepts as a straight copy (Matroska takes practically anything).
MP4_COPY = {"aac", "mp3", "mp2", "ac3", "eac3", "dts", "opus", "flac", "alac"}
FALLBACK = "eac3"

_probe_cache: dict[str, dict | None] = {}


# "Offset only → copy the dub as-is", whatever codec is chosen (set from the UI).
STATE = {"copy_offset_only": True, "cuts": [], "orig_dub": None,
         "codec_override": None, "fallback_note": None}


def can_copy(info: dict | None, container: str) -> bool:
    if not info:
        return False
    return (container or "mp4").lower() != "mp4" or info["codec"] in MP4_COPY


def _dub_codec(name: str, profile: str = "") -> str | None:
    if name == "aac":
        p = (profile or "").upper()
        if "HE-AACV2" in p:
            return "aac-hev2"
        if "HE-AAC" in p:
            return "aac-he"
        if "ELD" in p:
            return "aac-eld"
        if p == "LD":
            return "aac-ld"
    if name in FROM_DUB:
        return FROM_DUB[name]
    if name.startswith("pcm_"):
        if "f32" in name or "f64" in name:
            return "pcm32f"
        return "pcm24" if ("24" in name or "32" in name) else "pcm16"
    return None


def probe_audio(path: str) -> dict | None:
    """codec, bitrate (bps or None), channels of the first audio stream."""
    if not path:
        return None
    if path in _probe_cache:
        return _probe_cache[path]
    ffprobe = shutil.which("ffprobe")
    info = None
    if ffprobe:
        try:
            out = subprocess.run(
                [ffprobe, "-v", "error", "-show_entries",
                 "stream=codec_type,codec_name,profile,bit_rate,channels,channel_layout,sample_rate,start_time:stream_tags=BPS:format=bit_rate,start_time",
                 "-of", "json", path],
                capture_output=True, text=True, timeout=30,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            data = json.loads(out or "{}")
            streams = data.get("streams", [])
            audio = [s for s in streams if s.get("codec_type") == "audio"]
            if audio:
                a = audio[0]
                br = a.get("bit_rate") or (a.get("tags") or {}).get("BPS")
                if not br and len(streams) == 1:
                    br = (data.get("format") or {}).get("bit_rate")
                info = {"codec": a.get("codec_name", "?"),
                        "profile": a.get("profile") or "",
                        "bitrate": int(br) if br and str(br).isdigit() else None,
                        "channels": a.get("channels"),
                        "layout": a.get("channel_layout") or "",
                        "rate": int(a.get("sample_rate") or 0)}
                try:   # audio that starts later than the rest of its file (e.g. a video used as the dub)
                    starts = [float(x["start_time"]) for x in streams if x.get("start_time") not in (None, "N/A")]
                    d = float(a.get("start_time")) - min(starts)
                    info["delay"] = d if d > 0.001 else 0.0
                except (TypeError, ValueError):
                    info["delay"] = 0.0
        except Exception as exc:  # keep the app working whatever happens
            log.warning("Dub probe failed: %s", exc)
    _probe_cache[path] = info
    return info


def fit_bitrate(c: Codec, wanted: str | int | None, fallback: str = "192k") -> str | None:
    """Bitrate string the encoder will accept (None for lossless)."""
    if c.lossless:
        return None
    if isinstance(wanted, int):
        k = round(wanted / 1000)
    else:
        s = str(wanted or fallback).strip().lower().rstrip("k").rstrip("b").rstrip("k")
        try:
            k = round(float(s) / 1000) if float(s) > 10000 else round(float(s))
        except ValueError:
            k = int(fallback.rstrip("k"))
    k = max(c.min_kbps or 32, k)
    if c.rates:
        k = min(c.rates, key=lambda r: abs(r - k))
    if c.max_kbps:
        k = min(k, c.max_kbps)
    return f"{k}k"


def container_problem(c: Codec, container: str) -> str | None:
    if (container or "mp4").lower() != "mp4":
        return None
    if c.mp4 == "no":
        return f"{c.short} cannot go in MP4 — choose MKV"
    if c.mp4 == "exp":
        return f"{c.short} in MP4 plays in few players — MKV recommended"
    return None


def decide(audio_path: str, container: str, needs_stretch: bool, gui_bitrate: str) -> dict:
    """What an 'auto' export will do with the dub audio."""
    info = probe_audio(audio_path)
    mp4 = (container or "mp4").lower() == "mp4"
    if not info:
        c = BY_KEY[FALLBACK]
        return {"mode": "encode", "codec": c, "bitrate": fit_bitrate(c, gui_bitrate), "info": None,
                "why": "dub codec unknown"}
    name = info["codec"]
    if not needs_stretch and (not mp4 or name in MP4_COPY):
        return {"mode": "copy", "info": info}
    key = _dub_codec(name, info.get("profile", ""))
    c = BY_KEY.get(key) if key else None
    he_to_lc = False
    if c is not None and c.apple and sys.platform != "darwin":   # no CoreAudio outside macOS
        if c.key == "alac-at":
            c = BY_KEY["alac"]
        else:
            he_to_lc = c.key in ("aac-he", "aac-hev2", "aac-ld", "aac-eld")
            c = BY_KEY["aac-forced"]
    if c and not (mp4 and c.mp4 != "ok"):
        br = fit_bitrate(c, info["bitrate"]) if info.get("bitrate") else fit_bitrate(c, gui_bitrate)
        if he_to_lc and br and int(br.rstrip("k")) < 128:
            br = "128k"  # HE-AAC bitrates are far too low for AAC-LC
        return {"mode": "encode", "codec": c, "bitrate": br, "info": info,
                "why": "speed changes" if needs_stretch else "container needs it"}
    c = BY_KEY[FALLBACK]
    return {"mode": "encode", "codec": c, "bitrate": fit_bitrate(c, gui_bitrate), "info": info,
            "why": f"{name} not suitable for {'MP4' if mp4 else 'MKV'}"}


def _src(info) -> str:
    if not info:
        return "Dub: ?"
    s = f"Dub: {info['codec'].upper()}"
    if info.get("profile") and info["codec"] == "aac" and info["profile"].upper() != "LC":
        s += f" ({info['profile']})"
    if info.get("bitrate"):
        s += f" {round(info['bitrate'] / 1000)}k"
    if info.get("channels"):
        s += f" · {info['channels']}ch"
    return s


def describe(d: dict, offset_ms: float) -> str:
    if d["mode"] == "copy":
        return f"{_src(d.get('info'))}  →  copied without re-encoding, shifted {offset_ms:+.0f} ms"
    br = f" {d['bitrate']}" if d.get("bitrate") else ""
    return f"{_src(d.get('info'))}  →  re-encoded to {d['codec'].short}{br} ({d.get('why', '')})"


def _shift_args(offset_ms: float) -> list[str]:
    s = offset_ms / 1000.0
    if abs(s) < 0.0005:
        return []
    return ["-itsoffset", f"{s:.3f}"] if s > 0 else ["-ss", f"{-s:.3f}"]


def _to_copy(cmd: list[str], offset_ms: float) -> list[str]:
    """Turn the original export command into a stream-copy of the dub."""
    out: list[str] = []
    i, inputs = 0, 0
    while i < len(cmd):
        a = cmd[i]
        if a == "-i":
            inputs += 1
            if inputs == 2:
                out += _shift_args(offset_ms)
            out += [a, cmd[i + 1]]; i += 2; continue
        if a == "-filter_complex":
            i += 2; continue
        if a == "-map" and cmd[i + 1] == "[a]":
            out += ["-map", "1:a:0"]; i += 2; continue
        if a == "-c:a:0":
            out += ["-c:a:0", "copy"]; i += 2; continue
        if a == "-b:a:0":
            i += 2; continue
        out.append(a); i += 1
    return out


# --- multichannel (5.1 / 7.1) ------------------------------------------------------------
# Codecs that only take stereo, codecs that stop at 5.1, and codecs that need 5.1 rather
# than 5.1(side). Without this FFmpeg picks a layout on its own: e.g. 7.1 -> AC3 became 5.0
# (LFE lost) and 5.1(side) -> Opus failed.
_STEREO_ONLY = {"mp3", "mp2", "mp2-fixed", "opus-native", "aac-hev2"}
_EXACT_STEREO = {"aac-hev2"}      # parametric stereo: mono must be made stereo too
_MAX51_SIDE = {"ac3", "ac3-fixed", "eac3", "dts", "truehd"}
_MAX51 = {"aac-mf", "alac", "alac-at"}
_NO_SIDE = {"opus"}


_DEFAULT_LAYOUT = {3: "3.0", 4: "quad", 5: "5.0", 6: "5.1", 7: "6.1", 8: "7.1"}


def needs_layout_tag(info: dict | None) -> bool:
    """Multichannel audio with no channel layout (e.g. some 5.1 AAC/WAV files): encoders refuse it."""
    if not info:
        return False
    n, lay = info.get("channels") or 0, (info.get("layout") or "")
    return n > 2 and n in _DEFAULT_LAYOUT and (lay in ("", "unknown") or lay.endswith("channels"))


def tag_layout(ffmpeg: str, src: str, info: dict, out: str) -> str:
    """Clean copy of the dub as WAV: starts at its first sample, multichannel layout named."""
    af = ["-af", f"channelmap=channel_layout={_DEFAULT_LAYOUT[info['channels']]}"] if needs_layout_tag(info) else []
    lay = _DEFAULT_LAYOUT.get(info.get("channels") or 0, "")
    cmd = [ffmpeg, "-y", "-hide_banner", "-v", "error", "-i", src, "-map", "0:a:0", "-vn", "-sn", "-dn",
           *af, "-c:a", "pcm_s24le", out]
    r = subprocess.run(cmd, capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise RuntimeError("Could not read the dub's channels: " + (r.stderr or "")[-400:])
    if af:
        log.info("Dub has %d channels without a layout; treated as %s", info["channels"], lay)
    else:
        log.info("Dub audio starts %.0f ms into its file; prepared from its first sample", (info.get("delay") or 0) * 1000)
    return out


def layout_name(n: int | None) -> str:
    return {1: "mono", 2: "stereo", 3: "2.1", 6: "5.1", 7: "6.1", 8: "7.1"}.get(n or 0, f"{n}ch")


def channel_plan(c: Codec, info: dict | None) -> tuple[str | None, int | None]:
    """(output layout to force or None, resulting channel count) for encoding `info` with `c`."""
    n = (info or {}).get("channels") or 0
    lay = (info or {}).get("layout") or ""
    if not n:
        return None, None
    if c.key in _EXACT_STEREO:
        return ("stereo", 2) if n != 2 else (None, 2)
    if c.key in _STEREO_ONLY:
        return ("stereo", 2) if n > 2 else (None, n)
    if c.key in _MAX51_SIDE:
        return ("5.1(side)", 6) if n > 6 else (None, n)
    if c.key in _MAX51:
        if n > 6:
            return "5.1", 6
        return ("5.1", 6) if lay == "5.1(side)" else (None, n)
    if (c.family == "aac" or c.key in _NO_SIDE) and lay == "5.1(side)":
        return "5.1", 6
    return None, n


def _encode(orig_build, exporter, profile, output, prepared, c: Codec, bitrate: str | None, info=None):
    ex = profile.export
    new_ex = dataclasses.replace(ex, audio_codec=c.encoder, audio_bitrate=bitrate or "192k")
    cmd = orig_build(exporter, dataclasses.replace(profile, export=new_ex), output, prepared)
    if bitrate is None and "-b:a:0" in cmd:
        j = cmd.index("-b:a:0")
        del cmd[j:j + 2]
    # the dub's time starts at its first sample, exactly like the waveform and the preview
    # (some decoders - WMA, MP3 in AVI, audio delayed inside a video - would otherwise add 25-500 ms)
    if "-filter_complex" in cmd:
        j = cmd.index("-filter_complex") + 1
        if "[1:a]" in cmd[j] and "asetpts=N/SR/TB" not in cmd[j]:
            cmd[j] = cmd[j].replace("[1:a]", "[1:a]asetpts=N/SR/TB,", 1)
    elif "-filter:a:0" not in cmd:
        cmd[-1:-1] = ["-filter:a:0", "asetpts=N/SR/TB"]
    tail = list(c.extra)
    if c.strict or (ex.container == "mp4" and c.mp4 == "exp"):
        tail += ["-strict", "-2"]
    layout, out_ch = channel_plan(c, info)
    if layout:
        tail += ["-ch_layout:a:0", layout]
    rate = (info or {}).get("rate") or 0
    if c.encoder in ("mp2", "mp2fixed") and 0 < rate < 32000:
        tail += ["-ar:a:0", "48000"]          # MP2 at 16-24 kHz stops at 160k; use the normal rate
    if c.encoder == "libvorbis" and "-b:a:0" in cmd:
        # libvorbis refuses many bitrate / channel / rate combinations; quality mode always works
        j = cmd.index("-b:a:0")
        try:
            per_ch = int(str(cmd[j + 1]).rstrip("k")) / max(1, out_ch or (info or {}).get("channels") or 2)
        except ValueError:
            per_ch = 96
        q = max(0.0, min(10.0, round(per_ch / 16, 1)))
        cmd[j:j + 2] = ["-q:a:0", f"{q}"]
    if c.key == "dts" and "-b:a:0" in cmd:
        # the DTS encoder will not open below ~320k (stereo) / ~640k (5.1); use the standard rates
        j = cmd.index("-b:a:0") + 1
        floor = 768 if (out_ch or 2) > 2 else 320
        try:
            if int(str(cmd[j]).rstrip("k")) < floor:
                log.info("DTS needs at least %dk for %s; raising the bitrate", floor, layout_name(out_ch or 2))
                cmd[j] = f"{floor}k"
        except ValueError:
            pass
    cmd[-1:-1] = tail
    return cmd




# ---- Cuts: split the dub and insert / remove time at chosen points ---------------------
# A cut is {"src": seconds in the dub file, "gap_ms": milliseconds of video time}.
# gap_ms > 0 inserts silence before the rest of the dub (video has a pause the dub lacks);
# gap_ms < 0 removes that much dub audio right after the cut point.

def clean_cuts(cuts, dub_duration: float | None = None, drop_zero: bool = False) -> list[dict]:
    out = []
    for c in sorted(cuts or [], key=lambda c: float(c["src"])):
        src = float(c["src"])
        gap = float(c.get("gap_ms", 0.0))
        if src <= 0.0 or (dub_duration and src >= dub_duration) or (drop_zero and abs(gap) < 0.5):
            continue
        if out and abs(src - out[-1]["src"]) < 1e-3:
            out[-1]["gap_ms"] += gap
            continue
        out.append({"src": src, "gap_ms": gap})
    return out


def cut_segments(cuts, tempo: float):
    """[(start_src, end_src_or_None, pad_after_src)] for the cut dub, in dub-file seconds."""
    cuts = clean_cuts(cuts)
    segs = []
    start = 0.0
    for c in cuts:
        segs.append([start, c["src"], 0.0])
        g_src = c["gap_ms"] / 1000.0 * tempo   # video gap -> dub-file seconds (atempo applied later)
        if g_src >= 0:
            segs[-1][2] = g_src
            start = c["src"]
        else:
            start = c["src"] - g_src             # skip that much dub audio
    segs.append([start, None, 0.0])
    return [tuple(x) for x in segs if x[1] is None or x[1] > x[0] + 1e-4]


def cut_filter(cuts, tempo: float, input_label: str = "0:a") -> str:
    segs = cut_segments(cuts, tempo)
    n = len(segs)
    parts = [f"[{input_label}]asplit={n}" + "".join(f"[c{i}]" for i in range(n))] if n > 1 else []
    labels = []
    for i, (a, b, pad) in enumerate(segs):
        src = f"[c{i}]" if n > 1 else f"[{input_label}]"
        trim = f"atrim=start={a:.6f}" + (f":end={b:.6f}" if b is not None else "")
        chain = f"{src}{trim},asetpts=PTS-STARTPTS"
        if pad > 0:
            chain += f",apad=pad_dur={pad:.6f}"
        chain += f"[s{i}]"
        parts.append(chain)
        labels.append(f"[s{i}]")
    parts.append("".join(labels) + f"concat=n={n}:v=0:a=1[out]")
    return ";".join(parts)


def make_cut_audio(ffmpeg: str, src: str, cuts, tempo: float, out: str) -> str:
    """Render the cut dub to a WAV (24-bit) — used for export and for the preview."""
    cmd = [ffmpeg, "-y", "-hide_banner", "-v", "error", "-i", src, "-filter_complex",
           cut_filter(cuts, tempo), "-map", "[out]", "-vn", "-sn", "-c:a", "pcm_s24le", out]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise RuntimeError("Cutting the dub failed: " + (r.stderr or "")[-600:])
    return out


# --- the video file: what can go into MP4, which tracks to keep ---------------------------------
MP4_VIDEO_OK = {"h264", "hevc", "mpeg4", "mpeg2video", "mpeg1video", "av1", "vp9", "mjpeg", "vc1"}
TEXT_SUBS = {"subrip", "srt", "ass", "ssa", "mov_text", "webvtt", "text"}
_video_cache: dict = {}


def probe_video(path: str) -> dict:
    """{'vcodec', 'audio': [{codec, channels, title}], 'subs': [codec]} of the video file."""
    if path in _video_cache:
        return _video_cache[path]
    info = {"vcodec": "", "audio": [], "subs": []}
    ffprobe = shutil.which("ffprobe")
    if ffprobe and path:
        try:
            out = subprocess.run([ffprobe, "-v", "error", "-show_entries",
                                  "stream=codec_type,codec_name,channels:stream_tags=title:stream_disposition=attached_pic",
                                  "-of", "json", path], capture_output=True, text=True, timeout=30,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            for st in json.loads(out or "{}").get("streams", []):
                t = st.get("codec_type")
                if t == "video" and not info["vcodec"] and not (st.get("disposition") or {}).get("attached_pic"):
                    info["vcodec"] = st.get("codec_name", "")
                elif t == "audio":
                    info["audio"].append({"codec": st.get("codec_name", ""), "channels": st.get("channels") or 2,
                                          "title": (st.get("tags") or {}).get("title", "")})
                elif t == "subtitle":
                    info["subs"].append(st.get("codec_name", ""))
        except Exception as exc:
            log.warning("Video probe failed: %s", exc)
    _video_cache[path] = info
    return info


def video_problem(video_path: str, ex) -> str | None:
    """Why this video can't be stream-copied into the chosen container (None = fine)."""
    if (ex.container or "mp4").lower() != "mp4" or ex.transcode_video:
        return None
    vc = probe_video(video_path)["vcodec"]
    if vc and vc not in MP4_VIDEO_OK:
        return vc
    return None


def _finish(cmd: list[str], profile) -> list[str]:
    """Final touches on every export command: timestamps for MPEG files, every original audio
    track (converted to AAC where MP4 can't hold it), subtitles and fonts."""
    cmd = list(cmd)
    if "-i" in cmd and "+genpts" not in cmd:
        j = cmd.index("-i")
        cmd[j:j] = ["-fflags", "+genpts"]        # MPEG-PS / some AVI have packets without timestamps
    mp4 = (profile.export.container or "mp4").lower() == "mp4"
    vinfo = probe_video(profile.video_path)
    extra: list[str] = []
    if "0:a:0?" in cmd and len(vinfo["audio"]) >= 1:
        j = cmd.index("0:a:0?")
        cmd[j - 1:j + 1] = [x for i in range(len(vinfo["audio"])) for x in ("-map", f"0:a:{i}?")]
        # drop the original per-track options of output track 1, rebuild them for every original track
        k = cmd.index("-c:a:1")
        del cmd[k:k + 2]
        for opt in ("-metadata:s:a:1", "-disposition:a:1"):
            if opt in cmd:
                k = cmd.index(opt); del cmd[k:k + 2]
        for i, a in enumerate(vinfo["audio"]):
            n = i + 1
            if mp4 and a["codec"] not in MP4_COPY:
                extra += [f"-c:a:{n}", "aac", f"-b:a:{n}", "384k" if a["channels"] > 2 else "192k"]
                if a["channels"] > 6:
                    extra += [f"-ac:a:{n}", "6"]
            else:
                extra += [f"-c:a:{n}", "copy"]
            extra += [f"-metadata:s:a:{n}", f"title={a['title'] or 'Original'}", f"-disposition:a:{n}", "0"]
    subs = vinfo["subs"]
    if subs:
        if not mp4:
            extra += ["-map", "0:s?", "-c:s", "copy", "-map", "0:t?", "-c:t", "copy"]
        else:
            for i, sc in enumerate(subs):
                if sc in TEXT_SUBS:
                    extra += ["-map", f"0:s:{i}"]
            if any(sc in TEXT_SUBS for sc in subs):
                extra += ["-c:s", "mov_text"]
    if extra:
        # options go before the output path (and before -progress, which belongs to the run, not a stream)
        j = cmd.index("-progress") if "-progress" in cmd else len(cmd) - 1
        maps = [x for x in extra]
        cmd[j:j] = maps
    return cmd


def audio_decision(probe_path: str, ex, plan, must_encode: bool) -> dict:
    """One place that decides what happens to the dub audio on export.

    Returns {"mode": "copy"} | {"mode": "encode", "codec": Codec, "bitrate": str|None}
            | {"mode": "original"} (legacy presets: the original app's behaviour).
    """
    choice = STATE.get("codec_override") or ex.audio_codec
    if (choice in BY_KEY and STATE["copy_offset_only"] and not plan.needs_stretch and not must_encode
            and can_copy(probe_audio(probe_path), ex.container)):
        return {"mode": "copy"}
    if choice in BY_KEY:
        c = BY_KEY[choice]
        if ex.container == "mp4" and c.mp4 == "no":
            raise RuntimeError(f"{c.short} audio cannot be stored in MP4. Choose MKV as container, "
                               f"or another audio codec.")
        return {"mode": "encode", "codec": c, "bitrate": fit_bitrate(c, ex.audio_bitrate)}
    if choice != "auto":
        return {"mode": "original"}
    d = decide(probe_path, ex.container, plan.needs_stretch or must_encode, ex.audio_bitrate or "192k")
    if d["mode"] == "copy":
        return {"mode": "copy"}
    return {"mode": "encode", "codec": d["codec"], "bitrate": d.get("bitrate")}


# --- the export itself (called by Exporter.export / Exporter.build_command) ---------------------

def _base_build(exporter, profile, output, prepared):
    return exporter._build_base_command(profile, output, prepared)


def export(exporter, profile, output, progress_cb=None, total_duration=0.0):
    """Export, and if a hardware video encoder won't open, do it again on the CPU."""
    STATE["video_fallback"] = None
    try:
        return _export_audio(exporter, profile, output, progress_cb, total_duration)
    except Exception as exc:
        ex = profile.export
        if not ex.transcode_video or (ex.hwaccel or "auto") == "none":
            raise
        log.warning("Hardware video encoding failed (%s); retrying on the CPU", str(exc)[-300:])
        out = _export_audio(exporter, dataclasses.replace(profile, export=dataclasses.replace(ex, hwaccel="none")),
                            output, progress_cb, total_duration)
        STATE["video_fallback"] = ex.hwaccel or "auto"
        return out


def _export_audio(exporter, profile, output, progress_cb=None, total_duration=0.0):
    """Export, and if an Apple / Windows audio encoder refuses the audio, use FFmpeg's instead."""
    from synchron.core import sync_engine
    STATE["fallback_note"] = None
    try:
        return _export(exporter, profile, output, progress_cb, total_duration)
    except Exception as exc:
        plan = sync_engine.build_plan(profile.sync)
        cuts = clean_cuts(STATE.get("cuts"), drop_zero=True)
        try:
            d = audio_decision(profile.audio_path, profile.export, plan, bool(cuts))
        except Exception:
            raise exc
        c = d.get("codec") if d.get("mode") == "encode" else None
        msg = str(exc)
        if c is None or not (c.apple or c.encoder.endswith("_mf")) or STATE.get("codec_override"):
            raise
        if "encoder" not in msg.lower() and c.encoder not in msg:
            raise
        fallback = BY_KEY["alac" if c.key == "alac-at" else "aac-forced"]
        br = d.get("bitrate") or "192k"
        if fallback.key == "aac-forced" and br and br.rstrip("k").isdigit() and int(br.rstrip("k")) < 128:
            br = "128k"
        log.warning("%s refused to open (%s); retrying with %s %s", c.short, msg[-300:], fallback.short, br)
        STATE["codec_override"] = fallback.key
        try:
            out = _export(exporter, dataclasses.replace(
                profile, export=dataclasses.replace(profile.export, audio_bitrate=br)),
                output, progress_cb, total_duration)
        finally:
            STATE["codec_override"] = None
        STATE["fallback_note"] = (c.short, fallback.short, br)
        return out


def _export(exporter, profile, output, progress_cb=None, total_duration=0.0):
    """Prepare the dub when needed (cuts, unnamed channel layout, delayed start), then export."""
    import os
    import tempfile
    from synchron.core import sync_engine
    cuts = clean_cuts(STATE.get("cuts"), drop_zero=True)
    plan = sync_engine.build_plan(profile.sync)
    decision = audio_decision(profile.audio_path, profile.export, plan, bool(cuts))
    info0 = probe_audio(profile.audio_path)
    tag = decision["mode"] == "encode" and (needs_layout_tag(info0) or (info0 or {}).get("delay", 0) > 0.001)
    if not cuts and not tag:
        return exporter._export_base(profile, output, progress_cb, total_duration)
    tmpdir = tempfile.mkdtemp(prefix="synchron_")
    STATE["orig_dub"] = profile.audio_path
    try:
        src = profile.audio_path
        if tag:
            src = tag_layout(exporter._tools.ffmpeg, src, info0, os.path.join(tmpdir, "dub_layout.wav"))
        if cuts:
            log.info("Applying %d cut(s) to the dub", len(cuts))
            src = make_cut_audio(exporter._tools.ffmpeg, src, cuts, plan.tempo, os.path.join(tmpdir, "dub_cut.wav"))
        return exporter._export_base(dataclasses.replace(profile, audio_path=src), output, progress_cb,
                                     total_duration)
    finally:
        STATE["orig_dub"] = None
        shutil.rmtree(tmpdir, ignore_errors=True)


def build_command(exporter, profile, output, prepared_audio):
    """The FFmpeg command for this export: copy or encode the dub, keep tracks, final touches."""
    from synchron.core import sync_engine
    ex = profile.export
    plan = sync_engine.build_plan(profile.sync)
    orig_dub = STATE.get("orig_dub")       # set while exporting a prepared dub (cuts etc.)
    probe_path = orig_dub or profile.audio_path
    d = audio_decision(probe_path, ex, plan, bool(orig_dub))
    vc = video_problem(profile.video_path, ex)
    if vc:
        raise RuntimeError(f"The video ({vc.upper()}) can't be copied into MP4. Choose MKV as container, "
                           f"or turn on 'Re-encode video'.")
    if d["mode"] == "copy":
        info = probe_audio(probe_path) or {}
        delay = (info.get("delay") or 0.0) * 1000
        log.info("Copying dub audio as-is (%+.0f ms)", plan.offset_ms)
        base = _base_build(exporter, dataclasses.replace(profile, export=dataclasses.replace(ex, audio_codec="aac")),
                           output, None)
        cmd = _finish(_to_copy(base, plan.offset_ms - delay), profile)
        log.info("Export command: %s", " ".join(cmd))
        return cmd
    if d["mode"] == "original":
        return _base_build(exporter, profile, output, prepared_audio)
    log.info("Encoding dub audio: %s %s", d["codec"].short, d["bitrate"])
    cmd = _finish(_encode(_base_build, exporter, profile, output, prepared_audio, d["codec"], d["bitrate"],
                          probe_audio(probe_path)), profile)
    log.info("Export command: %s", " ".join(cmd))
    return cmd
