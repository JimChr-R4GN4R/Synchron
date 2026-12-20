"""Start a built package's app with the package's OWN Python, offscreen (CI smoke test on Mac / Windows).

usage: <package python> -s -E smoke_test.py <package app dir (with launch.py)> <package bin dir (ffmpeg)>

Checks that the bundled ffmpeg / ffprobe run, that every module the app needs imports from the package, and
that the main window opens and finds the bundled ffmpeg. Exits non-zero on any problem.
"""
import os
import subprocess
import sys

app_dir, bin_dir = (os.path.abspath(p) for p in sys.argv[1:3])
os.environ["PATH"] = bin_dir + os.pathsep + os.environ.get("PATH", "")   # as the launchers do
if sys.platform != "darwin":       # the Mac package keeps only the "cocoa" display plugin (CI Macs have a desktop)
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, app_dir)
os.chdir(app_dir)

for tool in ("ffmpeg", "ffprobe"):
    exe = os.path.join(bin_dir, tool + (".exe" if os.name == "nt" else ""))
    out = subprocess.run([exe, "-hide_banner", "-version"], capture_output=True, text=True, check=True).stdout
    print(out.splitlines()[0])

from PySide6.QtWidgets import QApplication  # noqa: E402

qapp = QApplication([])
import synchron  # noqa: E402
import synchron.app, synchron.gui.main_window, synchron.ui.main, synchron.updater  # noqa: E401,E402,F401
from synchron.config import load_config  # noqa: E402
from synchron.ui.window import MainWindow  # noqa: E402

w = MainWindow(load_config())
w.show()
qapp.processEvents()
if w.tools is None:
    sys.exit("SMOKE FAILED: the main window did not find the bundled ffmpeg")
print("SMOKE OK: Synchron", synchron.__version__, "on Python", sys.version.split()[0])
