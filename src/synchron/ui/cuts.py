"""Cuts in the dub: position maths, waveform display, preview audio and black-screen detection."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import QThread, Signal

from synchron.core import codecs as ext
from synchron.core.sync_engine import FIRST_SAMPLE
from synchron.core.ffmpeg_utils import _no_window_kwargs, atempo_chain, progress_seconds, run
from synchron.gui.hdwave import HD


# ---------------------------------------------------------------- position maths
def video_pos_of_cut(cuts: list[dict], index: int, offset_ms: float, tempo: float) -> float:
    """Video time (s) where cut ``index`` happens (where its gap starts)."""
    cuts = ext.clean_cuts(cuts)
    gaps = ext.effective_gaps(cuts, tempo)
    return offset_ms / 1000.0 + (cuts[index]["src"] + sum(gaps[:index])) / tempo


def video_pos_of_src(cuts: list[dict], src: float, offset_ms: float, tempo: float) -> float:
    """Video time (s) where the dub plays its file's second ``src``."""
    cuts = ext.clean_cuts(cuts)
    before = sum(g for c, g in zip(cuts, ext.effective_gaps(cuts, tempo)) if c["src"] <= src)
    return offset_ms / 1000.0 + (src + before) / tempo


def src_at_video(cuts: list[dict], video_s: float, offset_ms: float, tempo: float) -> float:
    """Dub-file time (s) that plays at video time ``video_s`` with the current cuts."""
    cuts = ext.clean_cuts(cuts)
    out_src = (video_s - offset_ms / 1000.0) * tempo   # position in the cut (concatenated) dub
    shift = 0.0                                         # cut-dub time minus dub-file time so far
    for c, g in zip(cuts, ext.effective_gaps(cuts, tempo)):
        start_in_out = c["src"] + shift                 # where this cut happens in the cut dub
        if out_src < start_in_out:
            break
        if g >= 0 and out_src < start_in_out + g:
            return c["src"]                             # inside an inserted gap
        shift += g
    return max(0.0, out_src - shift)


def cut_peaks(peaks: np.ndarray, duration: float, cuts: list[dict], tempo: float):
    """Samples of the cut dub (gaps become flat), for the waveform display."""
    cuts = ext.clean_cuts(cuts, duration)
    if not cuts or duration <= 0 or len(peaks) == 0:
        return peaks, duration
    r = len(peaks) / duration
    parts = []
    for a, b, pad in ext.cut_segments(cuts, tempo):
        i0 = int(round(a * r))
        i1 = len(peaks) if b is None else int(round(b * r))
        parts.append(peaks[i0:max(i0, i1)])
        if pad > 0:
            parts.append(np.zeros(int(round(pad * r)), dtype=peaks.dtype))
    out = np.concatenate(parts) if parts else peaks[:0]
    return out, len(out) / r


class CutWaveWorker(QThread):
    """Builds the waveform of the cut dub off the UI thread (it takes ~0.4 s for a 2-hour dub)."""
    done = Signal(object, int)

    def __init__(self, hd: HD, cuts: list[dict], tempo: float, token: int):
        super().__init__()
        self.hd, self.cuts, self.tempo, self.token = hd, [dict(c) for c in cuts], tempo, token

    def run(self) -> None:
        hd = self.hd
        if self.cuts:
            raw, _dur = cut_peaks(hd.raw, hd.dur, self.cuts, self.tempo)
            hd = HD(raw, hd.rate)
        self.done.emit(hd, self.token)


# ---------------------------------------------------------------- preview audio
def needs_preview_file(cuts: list[dict], tempo: float, player_handles_speed: bool) -> bool:
    """Whether the preview needs a rendered audio file. Without cuts the player plays the dub itself when
    it plays the speed the way the export will (pitch compensation from the Qt backend, or a pitch that is
    meant to change with the speed)."""
    if any(abs(c["gap_ms"]) >= 0.5 for c in ext.clean_cuts(cuts)):
        return True
    return abs(tempo - 1.0) > 1e-6 and not player_handles_speed


def player_offset_ms(offset_ms: float, latency_ms: float, delay_s: float, tempo: float,
                     from_preview_file: bool) -> float:
    """Offset for the preview player.

    Sound heard ``latency_ms`` late: start the dub that much earlier (preview only, never the export).
    A dub whose sound starts ``delay_s`` later inside its file (e.g. a video) is played that much late by
    the player, while the export starts it at its first sample; a preview file already starts there.
    """
    off = offset_ms - latency_ms
    if delay_s and not from_preview_file:
        off -= delay_s * 1000.0 / (tempo or 1.0)
    return off


@dataclass(frozen=True)
class PreviewPlan:
    """How the preview plays the dub (used by ``MainWindow._render_preview``)."""
    render: bool        # make a preview WAV: cuts, or a speed the player can't play right by itself
    bake_speed: bool    # the WAV holds the speed (pitch kept); False: the player plays the speed itself


def preview_plan(cuts: list[dict], tempo: float, keep_pitch: bool, player_handles_speed: bool) -> PreviewPlan:
    """Pitch kept: the speed goes into the preview WAV (atempo). Pitch changing with the speed: the WAV
    has only the cuts and the player plays it faster / slower, so the pitch follows, as in the export."""
    render = needs_preview_file(cuts, tempo, player_handles_speed)
    return PreviewPlan(render, render and keep_pitch)


def make_preview(ffmpeg: str, src: str, cuts: list[dict], tempo: float, out: str,
                 bake_speed: bool = True, track: int = 0) -> str:
    """Audio-only WAV for the preview with cuts AND speed already applied (pitch preserved).

    The player then plays plain PCM at normal rate: exact seeking and no video decoding of a dub that
    is a video file. ``bake_speed`` False: only the cuts are applied and the player plays the file
    faster / slower itself (when the pitch is meant to change with the speed).
    """
    chain = ",".join(atempo_chain(tempo)) if bake_speed and abs(tempo - 1.0) > 1e-6 else "anull"
    active = [c for c in ext.clean_cuts(cuts) if abs(c["gap_ms"]) >= 0.5]
    # the dub's time starts at its first sample, as in the export and the waveform (a dub whose sound
    # starts later inside its file, e.g. a video, would otherwise put the cuts that much too early)
    first = f"[0:a:{track}]{FIRST_SAMPLE}[d];"
    if active:
        fc = first + ext.cut_filter(active, tempo, "d") + f";[out]{chain}[p]"
    else:
        fc = first + f"[d]{chain}[p]"
    run([ffmpeg, "-y", "-hide_banner", "-v", "error", "-i", src, "-filter_complex", fc, "-map", "[p]",
         "-vn", "-sn", "-dn", "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", out])
    return out


class CutPreviewWorker(QThread):
    """Renders the preview WAV (cuts + speed) in the background."""
    done = Signal(str, int, float)
    failed = Signal(str)

    def __init__(self, ffmpeg: str, src: str, cuts: list[dict], tempo: float, out: str, token: int,
                 bake_speed: bool = True, track: int = 0):
        super().__init__()
        self.args = (ffmpeg, src, [dict(c) for c in cuts], tempo, out, bake_speed, track)
        self.token = token
        self.baked_tempo = float(tempo) if bake_speed else 1.0   # the speed inside the file; the player plays the rest

    def run(self) -> None:
        try:
            make_preview(*self.args)
            self.done.emit(self.args[4], self.token, self.baked_tempo)
        except Exception as exc:
            self.failed.emit(str(exc))


# preview files live in a private folder of this session: <temp>/synchron_preview_<pid>_xxxx
_PREVIEW_PREFIX = "synchron_preview_"
_preview_dir: str | None = None


def preview_path(token: int) -> str:
    global _preview_dir
    if not _preview_dir or not os.path.isdir(_preview_dir):
        _preview_dir = tempfile.mkdtemp(prefix=f"{_PREVIEW_PREFIX}{os.getpid()}_")
    return os.path.join(_preview_dir, f"dub_{token}.wav")


def cleanup_previews(keep: str | None = None) -> None:
    """Delete this session's old preview files, and the folders of sessions that are no longer running
    (e.g. after a crash)."""
    if _preview_dir and os.path.isdir(_preview_dir):
        for f in os.listdir(_preview_dir):
            p = os.path.join(_preview_dir, f)
            if p != keep:
                try:
                    os.remove(p)
                except OSError:
                    pass  # still in use by the player (Windows); removed next time
    base = tempfile.gettempdir()
    try:
        names = os.listdir(base)
    except OSError:
        return
    for name in names:
        if not name.startswith(_PREVIEW_PREFIX):
            continue
        try:
            pid = int(name[len(_PREVIEW_PREFIX):].split("_", 1)[0])
        except ValueError:
            continue
        if pid != os.getpid() and not _pid_running(pid):
            shutil.rmtree(os.path.join(base, name), ignore_errors=True)


def _pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


# ---------------------------------------------------------------- black screens
class BlackDetectWorker(QThread):
    """Finds black screens in the video with FFmpeg's blackdetect filter."""
    progress = Signal(float)
    done = Signal(list)
    failed = Signal(str)

    RE = re.compile(r"black_start:\s*([\d.]+)\s+black_end:\s*([\d.]+)\s+black_duration:\s*([\d.]+)")

    def __init__(self, ffmpeg: str, video: str, duration: float, min_len: float = 0.5):
        super().__init__()
        self.ffmpeg, self.video, self.duration, self.min_len = ffmpeg, video, duration, min_len
        self._proc = None
        self._cancelled = False

    def run(self) -> None:
        cmd = [self.ffmpeg, "-hide_banner", "-nostats", "-i", self.video, "-an", "-sn", "-dn",
               "-vf", f"scale=320:-2,blackdetect=d={self.min_len}:pic_th=0.97:pix_th=0.10",
               "-progress", "pipe:1", "-f", "null", "-"]
        found = []
        try:
            self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                          encoding="utf-8", errors="replace", **_no_window_kwargs())
            err_lines: list[str] = []
            t = threading.Thread(target=lambda: err_lines.extend(self._proc.stderr), daemon=True)
            t.start()
            for line in self._proc.stdout:
                secs = progress_seconds(line.strip())
                if secs is not None and self.duration > 0:
                    self.progress.emit(min(1.0, secs / self.duration))
            self._proc.wait()
            t.join(timeout=5)
            if self._cancelled:
                return                                  # stopped on purpose: no result, no error
            for line in err_lines:
                m = self.RE.search(line)
                if m:
                    found.append((float(m.group(1)), float(m.group(2))))
            if self._proc.returncode not in (0, None) and not found:
                raise RuntimeError("".join(err_lines)[-500:])
            self.done.emit(found)
        except Exception as exc:
            if not self._cancelled:
                self.failed.emit(str(exc))

    def stop(self) -> None:
        self._cancelled = True
        if self._proc and self._proc.poll() is None:
            self._proc.kill()
