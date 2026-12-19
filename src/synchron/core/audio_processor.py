"""Audio analysis (waveform peaks) and pitch-preserving time-stretch."""
from __future__ import annotations

import logging
import subprocess

import numpy as np

from synchron.core.ffmpeg_utils import FFmpegError, FFTools, atempo_chain, run, _no_window_kwargs

log = logging.getLogger(__name__)


def decode_mono(ffmpeg: str, audio_path: str, sample_rate: int = 8000) -> np.ndarray:
    """Decode the first audio stream of ``audio_path`` to mono float samples (-1..1)."""
    cmd = [
        ffmpeg, "-v", "error", "-i", audio_path, "-vn", "-sn", "-dn",
        "-ac", "1", "-ar", str(sample_rate), "-f", "s16le", "-",
    ]
    log.debug("Decoding waveform: %s", audio_path)
    proc = subprocess.run(cmd, capture_output=True, **_no_window_kwargs())
    if proc.returncode != 0 and not proc.stdout:
        raise FFmpegError(proc.stderr.decode("utf-8", "replace")[-500:] or "waveform decode failed")
    return np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def extract_peaks(tools: FFTools, audio_path: str, *, sample_rate: int = 8000,
                  num_peaks: int = 4000) -> tuple[np.ndarray, float]:
    """Decode ``audio_path`` to mono PCM and return (peaks[-1..1], duration_s).

    ``peaks`` has length ``num_peaks``; each value is the max absolute amplitude
    over its time bin — suitable for a compact waveform overview.
    """
    samples = decode_mono(tools.ffmpeg, audio_path, sample_rate)
    if samples.size == 0:
        return np.zeros(num_peaks, dtype=np.float32), 0.0

    duration = samples.size / sample_rate
    n = min(num_peaks, samples.size)
    # Bin samples and take per-bin peak magnitude (vectorised).
    edges = np.linspace(0, samples.size, n + 1).astype(np.int64)
    peaks = np.maximum.reduceat(np.abs(samples), edges[:-1]).astype(np.float32)
    if peaks.size < num_peaks:
        peaks = np.pad(peaks, (0, num_peaks - peaks.size))
    return peaks, duration


# --- time-stretch ---------------------------------------------------------

def rubberband_available() -> bool:
    """Whether the Rubberband time-stretch (pyrubberband + soundfile) is installed."""
    return _rubberband_available()


def _rubberband_available() -> bool:
    try:
        import pyrubberband  # noqa: F401
        import soundfile  # noqa: F401
        return True
    except Exception:
        return False


def _stretch_rubberband(src: str, dst: str, tempo: float) -> None:
    import pyrubberband as prb
    import soundfile as sf

    data, sr = sf.read(src, always_2d=True)
    # rubberband 'rate' > 1 => faster/shorter, matching our tempo definition.
    stretched = prb.time_stretch(data, sr, tempo)
    sf.write(dst, stretched, sr, subtype="FLOAT")   # 32-bit float: a 24-bit dub loses nothing
    log.info("Rubberband stretch tempo=%.6f -> %s", tempo, dst)


def _stretch_ffmpeg(tools: FFTools, src: str, dst: str, tempo: float) -> None:
    chain = ",".join(atempo_chain(tempo))
    run([tools.ffmpeg, "-y", "-v", "error", "-i", src, "-filter:a", chain, dst])
    log.info("FFmpeg atempo stretch tempo=%.6f -> %s", tempo, dst)


def stretch_rubberband(src: str, dst: str, tempo: float) -> None:
    """Stretch ``src`` to the WAV ``dst`` with Rubberband (pitch preserved); raises if it can't."""
    _stretch_rubberband(src, dst, tempo)


def time_stretch(tools: FFTools, src: str, dst: str, tempo: float,
                 backend: str = "auto") -> None:
    """Stretch/compress ``src`` to ``dst`` by ``tempo`` (pitch preserved).

    backend: "auto" (rubberband if installed else ffmpeg) | "rubberband" | "ffmpeg".
    """
    if abs(tempo - 1.0) < 1e-6:
        raise ValueError("tempo == 1.0; no stretch required")

    use_rb = backend == "rubberband" or (backend == "auto" and _rubberband_available())
    if use_rb:
        try:
            _stretch_rubberband(src, dst, tempo)
            return
        except Exception as exc:
            log.warning("Rubberband failed (%s); falling back to ffmpeg atempo.", exc)
    _stretch_ffmpeg(tools, src, dst, tempo)
