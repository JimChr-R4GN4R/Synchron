"""Start Synchron from a portable package (Mac .app / Windows folder): python launch.py [--classic]."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)

# Windows GUI start (pythonw) has no console: keep errors in a log file instead.
if sys.stderr is None or sys.stdout is None:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    log_dir = os.path.join(base, "Synchron")
    os.makedirs(log_dir, exist_ok=True)
    _log = open(os.path.join(log_dir, "launcher.log"), "a", encoding="utf-8", buffering=1)
    sys.stderr = sys.stderr or _log
    sys.stdout = sys.stdout or _log

# If the app ever crashes hard, write where it happened into the log (stderr = log file).
try:
    import faulthandler
    faulthandler.enable(file=sys.stderr, all_threads=True)
except Exception:
    pass

from synchron.app import main  # noqa: E402

sys.exit(main())
