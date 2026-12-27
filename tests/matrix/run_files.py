"""Every test file through the app's own reading paths: probe, waveform, preview (plain / cuts / speed),
black-screen detection, and loading into the real window.  usage: run_files.py SRC_DIR MEDIA   (SRC_DIR = the repo's src/)"""
import os, shutil, sys, time, traceback, subprocess
import numpy as np
APP, MEDIA = (os.path.abspath(x) for x in sys.argv[1:3])
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, APP); os.chdir(APP)
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication([])
errors = []
QMessageBox.exec = lambda self: errors.append("dialog: " + self.text()[:200]) or 0
QMessageBox.warning = staticmethod(lambda *a: errors.append("warning: " + str(a[2])[:200]))
QMessageBox.critical = staticmethod(lambda *a: errors.append("critical: " + str(a[2])[:200]))
from synchron.config import load_config
from synchron.core import codecs as E
from synchron.gui import hdwave
from synchron.ui import cuts as C
from synchron.i18n import lang
lang.code = "el"
from synchron.ui.window import MainWindow


def on_error(*exc):
    """Also printed: one outside the checks below ends the script."""
    traceback.print_exception(*exc)
    errors.append("".join(traceback.format_exception(*exc))[-400:])


sys.excepthook = on_error
ff = shutil.which("ffmpeg")


def pump(s):
    end = time.time() + s
    while time.time() < end:
        app.processEvents(); time.sleep(0.02)


def src_beep(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-map", "0:a:0", "-ac", "1", "-ar", "48000", "-f", "f32le", "-"],
                         capture_output=True).stdout
    a = np.abs(np.frombuffer(raw, np.float32)); h = np.flatnonzero(a > 0.12)
    return h[0] / 48000 if len(h) else None


rows = []
w = MainWindow(load_config()); w.resize(1280, 820); w.show(); pump(0.5)
w.set_video(os.path.join(MEDIA, "videos", "mp4_h264_aac.mp4")); pump(1.5)
for kind in ("dubs", "videos"):
    for f in sorted(os.listdir(os.path.join(MEDIA, kind))):
        p = os.path.join(MEDIA, kind, f); prob = []
        n0 = len(errors)
        try:
            info = E.probe_audio(p, shutil.which("ffprobe"))
            if kind == "dubs" and not info:
                prob.append("probe found no audio")
            # waveform (HD decode used by the timeline)
            if info:
                hd = hdwave.decode(ff, p, 8000)
                dur = len(hd.raw) / 8000 if hasattr(hd, "raw") else None
                peak = float(np.max(np.abs(hd.raw))) if hasattr(hd, "raw") and len(hd.raw) else 0.0
                if not dur or dur < 7.0:
                    prob.append(f"waveform length {dur}")
                if kind == "dubs" and peak < 0.2:
                    prob.append(f"waveform too quiet ({peak:.2f})")
            # preview proxy: as is, with a cut, with a speed change; the beep must stay where it belongs
            if kind == "dubs":
                b0 = src_beep(p)
                for cuts, tempo, name in (([], 1.0, "plain"), ([{"src": 1.0, "gap_ms": 500.0}], 1.0, "cut"),
                                          ([], 25 / 23.976, "speed")):
                    out = f"/tmp/matrix/prev_{name}.wav"
                    C.make_preview(ff, p, cuts, tempo, out)
                    b = src_beep(out)
                    want = (b0 + (0.5 if cuts else 0.0)) / tempo
                    if b is None or abs(b - want) > 0.03:
                        prob.append(f"preview {name}: beep {b} vs {want:.3f}")
            # the real window
            if kind == "dubs":
                w.set_dub(p)
            else:
                w.set_video(p)
            pump(2.5)
            lbl = E.describe_audio(w.dub_detail) or "?"
            if kind == "dubs" and "?" in lbl:
                prob.append("export line can't name the dub: " + lbl[:80])
        except Exception:
            prob.append("crash: " + traceback.format_exc().strip().splitlines()[-1][:200])
        prob += errors[n0:]
        rows.append((kind, f, prob))
        print(("OK  " if not prob else "FAIL") + f" {kind}/{f}" + ("" if not prob else "  " + " | ".join(prob)), flush=True)

# black-screen detection on every video
for f in sorted(os.listdir(os.path.join(MEDIA, "videos"))):
    p = os.path.join(MEDIA, "videos", f); res = {}
    bw = C.BlackDetectWorker(ff, p, 8.0)
    bw.done.connect(lambda l: res.setdefault("ok", l)); bw.failed.connect(lambda e: res.setdefault("err", e))
    bw.start(); t = time.time()
    while not res and time.time() - t < 60:
        pump(0.1)
    bw.wait(5000)
    print(("OK  " if "ok" in res else "FAIL") + f" blackdetect/{f} {res}", flush=True)
    rows.append(("black", f, [] if "ok" in res else [str(res)]))

w.setWindowModified(False); w.close(); pump(0.3)
bad = [r for r in rows if r[2]]
print(f"\n{len(rows)} checks, {len(bad)} with problems")
sys.exit(1 if bad else 0)   # a failing check fails CI
