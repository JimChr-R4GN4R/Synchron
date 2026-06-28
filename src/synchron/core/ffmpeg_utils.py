"""FFmpeg/FFprobe discovery and helpers."""
from __future__ import annotations

import logging
import shutil
import subprocess
from dataclasses import dataclass
from functools import lru_cache

log = logging.getLogger(__name__)

# Map a logical accelerator to its ffmpeg H.264 encoder name.
HWACCEL_ENCODERS: dict[str, str] = {
    "nvenc": "h264_nvenc",
    "qsv": "h264_qsv",
    "videotoolbox": "h264_videotoolbox",
    "amf": "h264_amf",
}
_CREATE_NO_WINDOW = 0x08000000  # Windows: suppress console flashes


class FFmpegError(RuntimeError):
    """Raised when an ffmpeg/ffprobe invocation fails."""


@dataclass(slots=True)
class FFTools:
    ffmpeg: str
    ffprobe: str


def _resolve(explicit: str, name: str) -> str:
    if explicit:
        return explicit
    found = shutil.which(name) or shutil.which(name + ".exe")
    if not found:
        raise FFmpegError(f"Could not locate '{name}'. Install FFmpeg or set its path in config.")
    return found


def resolve_tools(ffmpeg_path: str = "", ffprobe_path: str = "") -> FFTools:
    return FFTools(ffmpeg=_resolve(ffmpeg_path, "ffmpeg"),
                   ffprobe=_resolve(ffprobe_path, "ffprobe"))


def _no_window_kwargs() -> dict:
    import sys
    if sys.platform == "win32":
        return {"creationflags": _CREATE_NO_WINDOW}
    return {}


def run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    log.debug("exec: %s", " ".join(cmd))
    proc = subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        **_no_window_kwargs(),
    )
    if check and proc.returncode != 0:
        log.error("ffmpeg failed (%d): %s", proc.returncode, proc.stderr[-2000:])
        raise FFmpegError(proc.stderr.strip().splitlines()[-1] if proc.stderr else "ffmpeg failed")
    return proc


@lru_cache(maxsize=4)
def available_encoders(ffmpeg: str) -> frozenset[str]:
    """Return the set of HW-accel logical names whose encoder is available."""
    try:
        out = run([ffmpeg, "-hide_banner", "-encoders"], check=False).stdout
    except Exception as exc:  # pragma: no cover - defensive
        log.warning("Encoder probe failed: %s", exc)
        return frozenset()
    found = {name for name, enc in HWACCEL_ENCODERS.items() if enc in out}
    log.info("Available HW encoders: %s", sorted(found) or "none")
    return frozenset(found)


def pick_hwaccel(ffmpeg: str, preference: str) -> str | None:
    """Resolve the configured hwaccel preference to a usable encoder name."""
    if preference == "none":
        return None
    avail = available_encoders(ffmpeg)
    if preference == "auto":
        for name in ("nvenc", "qsv", "videotoolbox", "amf"):
            if name in avail:
                return HWACCEL_ENCODERS[name]
        return None
    if preference in avail:
        return HWACCEL_ENCODERS[preference]
    log.warning("Requested hwaccel '%s' unavailable; falling back to software.", preference)
    return None


def atempo_chain(tempo: float) -> list[str]:
    """Decompose an arbitrary tempo into chained atempo filters (each in [0.5, 2.0])."""
    if tempo <= 0:
        raise ValueError("tempo must be positive")
    factors: list[float] = []
    t = tempo
    while t > 2.0:
        factors.append(2.0)
        t /= 2.0
    while t < 0.5:
        factors.append(0.5)
        t /= 0.5
    factors.append(t)
    return [f"atempo={f:.6f}" for f in factors]
