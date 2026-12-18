"""Start the app using ONLY the module names present in a built package's site-packages.

Usage: startup_check.py <bundle site-packages> <app dir of the bundle (the folder with launch.py)>
Linux equivalents of the compiled libraries are taken from the dev venv, but only for names that the
package itself contains — so a library missing from the package makes this check fail.
"""
import os, sys, tempfile, subprocess
bundle_sp, app = sys.argv[1], sys.argv[2]
venv_sp = os.environ.get("DEV_SITE_PACKAGES", os.path.join(sys.prefix, "lib", "python3.14", "site-packages"))
names = {n for n in os.listdir(bundle_sp) if not n.endswith((".dist-info", ".txt"))}
tmp = tempfile.mkdtemp()
for n in names:
    key = n.split(".")[0].split("-")[0]
    if os.path.exists(os.path.join(venv_sp, n)):
        cands = [n]                     # same name (pure-python packages, numpy, PySide6, ...)
    else:                               # compiled module with a platform-specific file name
        cands = [x for x in os.listdir(venv_sp) if x.split(".")[0] == key and x.endswith((".so", ".py"))]
    src = os.path.join(venv_sp, cands[0]) if cands else os.path.join(bundle_sp, n)
    dst = os.path.join(tmp, n if not cands else cands[0])
    if not os.path.lexists(dst):
        os.symlink(src, dst)
code = f"""
import sys; sys.path[:] = [p for p in sys.path if 'site-packages' not in p] + [{tmp!r}, {app!r}]
import os; os.chdir({app!r})
from PySide6.QtWidgets import QApplication; app = QApplication([])
import synchron.app, synchron.gui.main_window, synchron.core.audio_processor, synchron.core.video_processor
import synchron.updater, synchron.ui.main
from synchron.config import load_config
from synchron.ui.window import MainWindow
w = MainWindow(load_config()); w.show(); app.processEvents()
print('STARTUP OK with', len({sorted(names)!r}), 'packages')
"""
r = subprocess.run([sys.executable, "-s", "-c", code], capture_output=True, text=True,
                   env={**os.environ, "QT_QPA_PLATFORM": "offscreen"}, timeout=120)
out = (r.stdout + r.stderr).strip().splitlines()
print("\n".join([l for l in out if "STARTUP" in l or "Error" in l or "Traceback" in l][-4:]) or "\n".join(out[-5:]))
sys.exit(0 if "STARTUP OK" in r.stdout else 1)
