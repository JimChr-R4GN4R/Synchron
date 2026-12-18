"""Media probing and the export pipeline (audio replacement / mux)."""
from __future__ import annotations

import logging
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

import ffmpeg  # ffmpeg-python, used for convenient probing

from synchron.core import codecs, sync_engine
from synchron.core.audio_processor import time_stretch
from synchron.core.ffmpeg_utils import (
    FFmpegError, FFTools, _no_window_kwargs, pick_hwaccel,
)
from synchron.models import ExportSettings, MediaInfo, SyncProfile

log = logging.getLogger(__name__)

ProgressCb = Callable[[float], None]  # 0.0..1.0


def _frac(value: str) -> float:
    if "/" in value:
        num, den = value.split("/", 1)
        den_f = float(den)
        return float(num) / den_f if den_f else 0.0
    return float(value or 0)


def probe(tools: FFTools, path: str) -> MediaInfo:
    """Return :class:`MediaInfo` for a media file via ffprobe."""
    try:
        data = ffmpeg.probe(path, cmd=tools.ffprobe)
    except ffmpeg.Error as exc:  # type: ignore[attr-defined]
        raise FFmpegError(f"ffprobe failed for {path}: {exc.stderr!r}") from exc

    info = MediaInfo(path=path)
    info.duration = float(data.get("format", {}).get("duration", 0.0) or 0.0)
    for st in data.get("streams", []):
        if st.get("codec_type") == "video" and not info.has_video:
            info.has_video = True
            info.width = int(st.get("width", 0) or 0)
            info.height = int(st.get("height", 0) or 0)
            info.fps = _frac(st.get("avg_frame_rate") or st.get("r_frame_rate") or "0") or info.fps
        elif st.get("codec_type") == "audio" and not info.has_audio:
            info.has_audio = True
            info.sample_rate = int(st.get("sample_rate", 0) or 0)
            info.channels = int(st.get("channels", 0) or 0)
    log.info("Probed %s: %.2fs %dx%d @%.3ffps audio=%s",
             Path(path).name, info.duration, info.width, info.height, info.fps, info.has_audio)
    return info


class Exporter:
    """Builds and runs the FFmpeg export command for a :class:`SyncProfile`."""

    def __init__(self, tools: FFTools, stretch_backend: str = "auto") -> None:
        self._tools = tools
        self._backend = stretch_backend

    # -- command construction ------------------------------------------------
    def _video_args(self, ex: ExportSettings) -> list[str]:
        if not ex.transcode_video:
            return ["-c:v", "copy"]
        enc = pick_hwaccel(self._tools.ffmpeg, ex.hwaccel)
        if enc:
            log.info("Transcoding video with %s", enc)
            return ["-c:v", enc, "-cq", ex.video_quality, "-b:v", "0"]
        log.info("Transcoding video with libx264 (software)")
        return ["-c:v", "libx264", "-crf", ex.video_quality, "-preset", "medium"]

    def build_command(self, profile: SyncProfile, output: str,
                      prepared_audio: str | None) -> list[str]:
        """The full export command: audio codec choice, copy / encode, kept tracks (see ``codecs``)."""
        return codecs.build_command(self, profile, output, prepared_audio)

    def _build_base_command(self, profile: SyncProfile, output: str,
                            prepared_audio: str | None) -> list[str]:
        """Basic command (offset / tempo filter, mapping, codecs) that ``codecs`` builds on."""
        ex = profile.export
        plan = sync_engine.build_plan(profile.sync)
        audio_input = prepared_audio or profile.audio_path
        apply_tempo = prepared_audio is None  # pre-stretched audio already has tempo baked in

        cmd = [self._tools.ffmpeg, "-y", "-hide_banner", "-v", "error",
               "-i", profile.video_path, "-i", audio_input]

        afilter = sync_engine.audio_filter(plan, apply_tempo=apply_tempo)
        cmd += ["-filter_complex", afilter]

        # Stream mapping: dubbed track first (default), optional original second.
        cmd += ["-map", "0:v:0", "-map", "[a]"]
        if ex.keep_original_audio:
            cmd += ["-map", "0:a:0?"]

        cmd += self._video_args(ex)
        cmd += ["-c:a:0", ex.audio_codec, "-b:a:0", ex.audio_bitrate]
        cmd += ["-metadata:s:a:0", "title=Dubbed", "-disposition:a:0", "default"]
        if ex.keep_original_audio:
            cmd += ["-c:a:1", "copy", "-metadata:s:a:1", "title=Original",
                    "-disposition:a:1", "0"]

        if ex.container == "mp4":
            cmd += ["-movflags", "+faststart"]
        cmd += ["-progress", "pipe:1", "-nostats", output]
        return cmd

    # -- execution -----------------------------------------------------------
    def export(self, profile: SyncProfile, output: str,
               progress_cb: ProgressCb | None = None,
               total_duration: float = 0.0) -> str:
        """Export with cuts, encoder fallbacks and CPU fallback for video (see ``codecs``)."""
        return codecs.export(self, profile, output, progress_cb, total_duration)

    def _export_base(self, profile: SyncProfile, output: str,
                     progress_cb: ProgressCb | None = None,
                     total_duration: float = 0.0) -> str:
        prepared: str | None = None
        plan = sync_engine.build_plan(profile.sync)

        # Pre-render high-quality stretch only when pitch preservation + a real
        # backend is desired; otherwise inline atempo handles it.
        if plan.needs_stretch and profile.sync.preserve_pitch and self._backend != "ffmpeg":
            prepared = str(Path(tempfile.mkdtemp(prefix="synchron_")) / "stretched.wav")
            try:
                time_stretch(self._tools, profile.audio_path, prepared, plan.tempo, self._backend)
            except Exception as exc:
                log.warning("Pre-stretch failed (%s); using inline atempo.", exc)
                prepared = None

        cmd = self.build_command(profile, output, prepared)
        self._run_with_progress(cmd, progress_cb, total_duration)
        log.info("Export complete: %s", output)
        return output

    def _run_with_progress(self, cmd: list[str], cb: ProgressCb | None,
                           total: float) -> None:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", **_no_window_kwargs(),
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.strip()
            if cb and total > 0 and line.startswith("out_time_ms="):
                try:
                    secs = int(line.split("=", 1)[1]) / 1_000_000
                    cb(min(secs / total, 0.999))
                except ValueError:
                    pass
        proc.wait()
        if proc.returncode != 0:
            err = (proc.stderr.read() if proc.stderr else "") or "export failed"
            raise FFmpegError(err.strip().splitlines()[-1] if err.strip() else "export failed")
        if cb:
            cb(1.0)
