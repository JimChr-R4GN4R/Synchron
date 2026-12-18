"""Cuts in the dub: position maths, waveform display, preview audio and black-screen detection."""
from __future__ import annotations

import os
import re
import subprocess
import tempfile

import numpy as np
from PySide6.QtCore import QThread, Signal

from synchron.core import codecs as ext

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ---------------------------------------------------------------- position maths
def video_pos_of_cut(cuts: list[dict], index: int, offset_ms: float, tempo: float) -> float:
    """Video time (s) where cut ``index`` happens (where its gap starts)."""
    cuts = ext.clean_cuts(cuts)
    c = cuts[index]
    g_before = sum(x["gap_ms"] / 1000.0 * tempo for x in cuts[:index])
    return offset_ms / 1000.0 + (c["src"] + g_before) / tempo


def src_at_video(cuts: list[dict], video_s: float, offset_ms: float, tempo: float) -> float:
    """Dub-file time (s) that plays at video time ``video_s`` with the current cuts."""
    cuts = ext.clean_cuts(cuts)
    out_src = (video_s - offset_ms / 1000.0) * tempo   # position in the cut (concatenated) dub
    shift = 0.0                                         # cut-dub time minus dub-file time so far
    for c in cuts:
        start_in_out = c["src"] + shift                 # where this cut happens in the cut dub
        if out_src < start_in_out:
            break
        g = c["gap_ms"] / 1000.0 * tempo
        if g >= 0 and out_src < start_in_out + g:
            return c["src"]                             # inside an inserted gap
        shift += g
    return max(0.0, out_src - shift)


def cut_peaks(peaks: np.ndarray, duration: float, cuts: list[dict], tempo: float):
    """Peaks of the cut dub (gaps become flat), for the waveform display."""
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


# ---------------------------------------------------------------- preview audio
def make_preview(ffmpeg: str, src: str, cuts: list[dict], tempo: float, out: str) -> str:
    """Audio-only WAV for the preview with cuts AND speed already applied (pitch preserved).

    The player then plays plain PCM at normal rate: exact seeking, no video decoding of a dub that
    is a video file, no playback-rate tricks — so the preview does not stutter.
    """
    from synchron.core.ffmpeg_utils import atempo_chain
    chain = ",".join(atempo_chain(tempo)) if abs(tempo - 1.0) > 1e-6 else "anull"
    active = [c for c in ext.clean_cuts(cuts) if abs(c["gap_ms"]) >= 0.5]
    if active:
        fc = ext.cut_filter(active, tempo) + f";[out]{chain}[p]"
    else:
        fc = f"[0:a]{chain}[p]"
    cmd = [ffmpeg, "-y", "-hide_banner", "-v", "error", "-i", src, "-filter_complex", fc, "-map", "[p]",
           "-vn", "-sn", "-dn", "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", out]
    r = subprocess.run(cmd, capture_output=True, text=True, creationflags=NO_WINDOW)
    if r.returncode != 0:
        raise RuntimeError("Preview audio failed: " + (r.stderr or "")[-400:])
    return out


class CutPreviewWorker(QThread):
    """Renders the preview WAV (cuts + speed) in the background."""
    done = Signal(str, int, float)
    failed = Signal(str)

    def __init__(self, ffmpeg: str, src: str, cuts: list[dict], tempo: float, out: str, token: int):
        super().__init__()
        self.args = (ffmpeg, src, [dict(c) for c in cuts], tempo, out)
        self.token = token

    def run(self) -> None:
        try:
            make_preview(*self.args)
            self.done.emit(self.args[4], self.token, float(self.args[3]))
        except Exception as exc:
            self.failed.emit(str(exc))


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

    def run(self) -> None:
        cmd = [self.ffmpeg, "-hide_banner", "-nostats", "-i", self.video, "-an", "-sn", "-dn",
               "-vf", f"scale=320:-2,blackdetect=d={self.min_len}:pic_th=0.97:pix_th=0.10",
               "-progress", "pipe:1", "-f", "null", "-"]
        found = []
        try:
            self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                          creationflags=NO_WINDOW)
            import threading
            err_lines: list[str] = []
            t = threading.Thread(target=lambda: err_lines.extend(self._proc.stderr), daemon=True)
            t.start()
            for line in self._proc.stdout:
                if line.startswith("out_time_ms=") and self.duration > 0:
                    try:
                        self.progress.emit(min(1.0, int(line.split("=")[1]) / 1e6 / self.duration))
                    except ValueError:
                        pass
            self._proc.wait()
            t.join(timeout=5)
            for line in err_lines:
                m = self.RE.search(line)
                if m:
                    found.append((float(m.group(1)), float(m.group(2))))
            if self._proc.returncode not in (0, None) and not found:
                raise RuntimeError("".join(err_lines)[-500:])
            self.done.emit(found)
        except Exception as exc:
            self.failed.emit(str(exc))

    def stop(self) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.kill()


def preview_path(token: int) -> str:
    d = os.path.join(tempfile.gettempdir(), "synchron_preview")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, f"dub_cut_{os.getpid()}_{token}.wav")


def cleanup_previews(keep: str | None = None) -> None:
    d = os.path.join(tempfile.gettempdir(), "synchron_preview")
    if not os.path.isdir(d):
        return
    for f in os.listdir(d):
        p = os.path.join(d, f)
        if p != keep and f.startswith(f"dub_cut_{os.getpid()}_"):
            try:
                os.remove(p)
            except OSError:
                pass  # still in use by the player (Windows); removed next time
