"""Background QThread workers so the UI never blocks on FFmpeg."""
from __future__ import annotations

import copy
import logging
import time
from collections.abc import Iterable

import numpy as np
from PySide6.QtCore import QThread, Signal

from synchron.core.audio_processor import extract_peaks
from synchron.core.ffmpeg_utils import FFTools, stop_running
from synchron.core.video_processor import Exporter
from synchron.models import SyncProfile

log = logging.getLogger(__name__)


class WaveformWorker(QThread):
    done = Signal(np.ndarray, float)
    failed = Signal(str)

    def __init__(self, tools: FFTools, audio_path: str, sample_rate: int,
                 num_peaks: int) -> None:
        super().__init__()
        self._tools, self._path = tools, audio_path
        self._sr, self._n = sample_rate, num_peaks

    def run(self) -> None:
        try:
            peaks, duration = extract_peaks(
                self._tools, self._path, sample_rate=self._sr, num_peaks=self._n)
            self.done.emit(peaks, duration)
        except Exception as exc:  # noqa: BLE001
            log.exception("Waveform extraction failed")
            self.failed.emit(str(exc))


class ExportWorker(QThread):
    progress = Signal(float)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, exporter: Exporter, profile: SyncProfile, output: str,
                 total_duration: float) -> None:
        super().__init__()
        # a snapshot: settings changed in the window while exporting must not affect this export
        self._exporter, self._profile = exporter, copy.deepcopy(profile)
        self._output, self._total = output, total_duration
        self.output = output

    def run(self) -> None:
        try:
            self._exporter.export(self._profile, self._output,
                                  self.progress.emit, self._total)
            self.done.emit(self._output)
        except Exception as exc:  # noqa: BLE001
            log.exception("Export failed")
            self.failed.emit(str(exc))


def stop_jobs(workers: Iterable[QThread | None], timeout_s: float = 5.0) -> bool:
    """End the background jobs (waveform, preview) when the app closes, instead of waiting for them:
    decoding the waveform of a 2-hour file takes half a minute.

    Kills their ffmpeg (``stop_running``) and waits for the threads, killing again for a job that started
    its ffmpeg meanwhile. Gives up after ``timeout_s`` so the window always closes; returns whether every
    job ended. The export is not one of these jobs: it has its own cancel().
    """
    deadline = time.monotonic() + timeout_s
    stop_running()
    for w in [w for w in workers if w is not None]:
        while not w.wait(100):
            if time.monotonic() >= deadline:
                log.warning("A background job is still running after %.0f s; closing anyway", timeout_s)
                return False
            stop_running()
    return True
