"""Closing the window doesn't wait for the waveform / preview jobs (a 2-hour waveform takes half a minute)."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import threading
import time

import pytest

from synchron.core import ffmpeg_utils as F
from synchron.core.audio_processor import decode_mono
from synchron.gui.workers import stop_jobs

SLEEP = [sys.executable, "-c", "import time; time.sleep(30)"]


def in_thread(fn):
    res = {}

    def go():
        try:
            res["value"] = fn()
        except Exception as exc:
            res["error"] = exc
    t = threading.Thread(target=go, daemon=True)
    t.start()
    return t, res


def wait_started(n=1, timeout=10.0):
    end = time.time() + timeout
    while len(F._running) < n and time.time() < end:
        time.sleep(0.01)
    assert len(F._running) >= n


def test_run_capture_works_as_before():
    p = F.run_capture([sys.executable, "-c", "import sys; print('ok'); sys.stderr.write('e')"], text=True)
    assert p.returncode == 0 and p.stdout.strip() == "ok" and p.stderr == "e"
    assert not F._running and not F._stopped
    p = F.run([sys.executable, "-c", "print('x')"])
    assert p.stdout.strip() == "x"


def test_stop_running_ends_the_process_and_raises():
    t, res = in_thread(lambda: F.run_capture(SLEEP))
    wait_started()
    start = time.time()
    F.stop_running()
    t.join(5)
    assert not t.is_alive() and time.time() - start < 5
    assert isinstance(res.get("error"), F.FFmpegError)
    assert not F._running and not F._stopped


def test_a_cancelled_ffmpeg_ends_before_its_first_output():
    """In 4K that takes seconds and 1 GB: jumping around with the dub's picture on had up to 19 of them running."""
    cancel = threading.Event()
    t, res = in_thread(lambda: F.run_streaming(SLEEP, lambda data: None, cancel.is_set))
    wait_started()
    cancel.set()
    t.join(5)
    assert not t.is_alive() and "stopped" in str(res["error"]) and not F._running


def test_stop_running_with_nothing_running():
    F.stop_running()
    assert not F._running and not F._stopped


@pytest.mark.skipif(sys.platform == "win32" or not shutil.which("ffmpeg"), reason="needs ffmpeg and a FIFO")
def test_waveform_decode_stops():
    # ffmpeg waits forever on a FIFO nobody writes to: like a long decode, but deterministic
    d = tempfile.mkdtemp()
    fifo = os.path.join(d, "dub.wav")
    os.mkfifo(fifo)
    try:
        t, res = in_thread(lambda: decode_mono(shutil.which("ffmpeg"), fifo))
        wait_started()
        F.stop_running()
        t.join(5)
        assert not t.is_alive()
        assert isinstance(res.get("error"), F.FFmpegError)
    finally:
        shutil.rmtree(d, ignore_errors=True)


class FakeJob:
    """A worker whose job only ends when its process is stopped."""

    def __init__(self):
        self.t, self.res = in_thread(self._run)

    def _run(self):
        return F.run_capture(SLEEP)

    def wait(self, ms):
        self.t.join(ms / 1000)
        return not self.t.is_alive()


def test_closing_stops_the_jobs_instead_of_waiting():
    jobs = [FakeJob(), FakeJob()]
    wait_started(2)
    start = time.time()
    assert stop_jobs(jobs)
    assert time.time() - start < 5
    assert all(not j.t.is_alive() for j in jobs)
    assert not F._running


def test_closing_also_stops_a_job_that_starts_its_process_late():
    late = {}

    class LateJob(FakeJob):
        def _run(self):
            time.sleep(0.3)                     # starts ffmpeg after the first stop_running()
            late["started"] = True
            return F.run_capture(SLEEP)

    job = LateJob()
    start = time.time()
    assert stop_jobs([job])
    assert late.get("started") and not job.t.is_alive()
    assert time.time() - start < 5


def test_closing_gives_up_after_the_time_limit():
    class Stuck:                                # a job that never ends and has no ffmpeg to kill
        def wait(self, ms):
            time.sleep(ms / 1000)
            return False
    start = time.time()
    assert stop_jobs([Stuck(), None], timeout_s=0.5) is False
    assert time.time() - start < 3


def test_run_capture_takes_the_callers_creationflags():
    # _no_window_kwargs() sets creationflags on Windows; a caller's own value must not raise TypeError
    p = F.run_capture([sys.executable, "-c", "print('ok')"], text=True, creationflags=0)
    assert p.stdout.strip() == "ok"
