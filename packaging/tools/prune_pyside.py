"""Prune a macOS PySide6 install down to what Synchron needs.

Usage: python prune_pyside.py <site-packages>
Keeps the Python modules Synchron imports, a set of runtime plugins, and every
Qt framework / dylib those binaries depend on (transitively). Deletes the rest.
"""
import os, re, shutil, sys
from macholib.MachO import MachO

SP = sys.argv[1]
PS = os.path.join(SP, "PySide6")
QT = os.path.join(PS, "Qt")
LIB = os.path.join(QT, "lib")

KEEP_MODULES = {"QtCore", "QtGui", "QtWidgets", "QtMultimedia", "QtMultimediaWidgets", "QtNetwork"}
KEEP_PLUGIN_DIRS = {"platforms", "multimedia", "styles", "imageformats", "iconengines",
                    "tls", "networkinformation", "permissions"}

def deps(path):
    out = set()
    try:
        m = MachO(path)
    except Exception:
        return out
    for h in m.headers:
        for _lc, _cmd, data in h.commands:
            if isinstance(data, bytes):
                s = data.split(b"\0", 1)[0].decode(errors="ignore")
                if s.startswith("@") or s.startswith("/"):
                    out.add(s)
    return out

def resolve(name):
    """Map a load path to a framework dir name or dylib file in Qt/lib."""
    m = re.search(r"(Qt\w+)\.framework", name)
    if m:
        return ("fw", m.group(1))
    base = os.path.basename(name)
    if base.endswith(".dylib") and os.path.exists(os.path.join(LIB, base)):
        return ("dylib", base)
    return None

# 1) remove unneeded top-level PySide6 binaries, stubs, tool apps
for f in os.listdir(PS):
    p = os.path.join(PS, f)
    if f.endswith(".app"):
        shutil.rmtree(p); continue
    if f.endswith(".abi3.so") and f.split(".")[0] not in KEEP_MODULES:
        os.remove(p); continue
    if f.endswith(".pyi") or f.startswith("libpyside6qml"):   # QML support is not used
        os.remove(p); continue
    # Qt developer tools (qsb, balsam, qmlls, ...) are Mach-O executables we never run
    if os.path.isfile(p) and not f.endswith((".so", ".dylib", ".py", ".json")):
        with open(p, "rb") as fh:
            if fh.read(4) in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe"):
                os.remove(p); continue
for d in ["qml", "metatypes", "libexec"]:
    shutil.rmtree(os.path.join(QT, d), ignore_errors=True)
for d in os.listdir(os.path.join(QT, "plugins")):
    if d not in KEEP_PLUGIN_DIRS:
        shutil.rmtree(os.path.join(QT, "plugins", d))
# keep only the cocoa platform plugin
for f in os.listdir(os.path.join(QT, "plugins", "platforms")):
    if "cocoa" not in f:
        os.remove(os.path.join(QT, "plugins", "platforms", f))
# the PDF image plugin needs QtPdf, which is not shipped
pdf = os.path.join(QT, "plugins", "imageformats", "libqpdf.dylib")
if os.path.exists(pdf):
    os.remove(pdf)
# translations: keep only qtbase (Greek/English UI strings for dialogs)
tr = os.path.join(QT, "translations")
for f in os.listdir(tr):
    if not (f.startswith("qtbase_") or f.startswith("qtmultimedia_")):
        os.remove(os.path.join(tr, f))

# 2) dependency closure
roots = [os.path.join(PS, f) for f in os.listdir(PS) if f.endswith(".so")]
roots += [os.path.join(SP, "shiboken6", f) for f in os.listdir(os.path.join(SP, "shiboken6")) if f.endswith((".so", ".dylib"))]
for dp, _, fs in os.walk(os.path.join(QT, "plugins")):
    roots += [os.path.join(dp, f) for f in fs if f.endswith(".dylib")]

keep_fw, keep_dylib = set(), set()
todo = list(roots)
seen = set()
while todo:
    p = todo.pop()
    if p in seen:
        continue
    seen.add(p)
    for d in deps(p):
        r = resolve(d)
        if not r:
            continue
        kind, name = r
        if kind == "fw" and name not in keep_fw:
            keep_fw.add(name)
            todo.append(os.path.join(LIB, name + ".framework", "Versions", "A", name))
        elif kind == "dylib" and name not in keep_dylib:
            keep_dylib.add(name)
            todo.append(os.path.join(LIB, name))

# versioned dylib symlink targets (libavcodec.63.dylib -> libavcodec.63.1.102.dylib)
for name in list(keep_dylib):
    p = os.path.join(LIB, name)
    if os.path.islink(p):
        keep_dylib.add(os.path.basename(os.path.realpath(p)))
    stem = name.split(".")[0]
    for f in os.listdir(LIB):
        if f.startswith(stem + ".") and f.endswith(".dylib"):
            keep_dylib.add(f)

removed = []
for f in os.listdir(LIB):
    p = os.path.join(LIB, f)
    if f.endswith(".framework"):
        if f[:-10] not in keep_fw:
            shutil.rmtree(p); removed.append(f)
    elif f.endswith(".dylib"):
        if f not in keep_dylib:
            os.remove(p); removed.append(f)

print("kept frameworks:", sorted(keep_fw))
print("kept dylibs:", sorted(keep_dylib))
print("removed", len(removed), "items")
